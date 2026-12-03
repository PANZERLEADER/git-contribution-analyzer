from __future__ import annotations

import contextlib
import re
import subprocess
import threading
from collections.abc import Iterable
from datetime import UTC, datetime
from pathlib import Path

from git_contribution_analyzer.domain.errors import WorkspaceError
from git_contribution_analyzer.domain.models.git_history import (
    GitCommit,
    GitFileChange,
    GitIdentity,
    GitRef,
)

REVERT_PATTERN = re.compile(r"This reverts commit ([0-9a-fA-F]{7,64})\.")

_COMMIT_MARKER = b"\x1e\x02GCA_COMMIT\x1f"
_HEADER_END = b"\x1fGCA_END\x03\x1e"
_BATCHED_LOG_FORMAT = (
    "%x1e%x02GCA_COMMIT%x1f"
    "%H%x00%P%x00%an%x00%ae%x00%cn%x00%ce%x00%aI%x00%cI%x00%T%x00%s%x00%b"
    "%x1fGCA_END%x03%x1e"
)
_CHANGE_TYPE_MAP = {
    "A": "ADD",
    "M": "MODIFY",
    "D": "DELETE",
    "R": "RENAME",
    "C": "COPY",
    "T": "MODIFY",
}
_BATCH_SIZE = 400


class NativeGitHistory:
    def __init__(self, repository_root: Path) -> None:
        self.repository_root = repository_root.resolve()
        self._mailmap_cache: dict[tuple[str, str], tuple[str, str, str, bool]] = {}
        self._skipped_non_commit_refs: tuple[str, ...] = ()

    @property
    def skipped_non_commit_refs(self) -> tuple[str, ...]:
        """最近一次 list_refs() 调用中被安全跳过的非 commit 引用(如指向 blob/tree 的 tag)."""
        return self._skipped_non_commit_refs

    def is_shallow_repository(self) -> bool:
        """检测当前仓库是否为浅克隆(shallow clone), 浅克隆会截断完整历史与发布标签追踪."""
        result = self._run("rev-parse", "--is-shallow-repository", check=False)
        if result.returncode == 0:
            return result.stdout.decode("ascii", errors="replace").strip().lower() == "true"
        shallow_path = self._run("rev-parse", "--git-path", "shallow", check=False)
        if shallow_path.returncode == 0:
            raw_path = shallow_path.stdout.decode("utf-8", errors="replace").strip()
            if raw_path:
                candidate = Path(raw_path)
                if not candidate.is_absolute():
                    candidate = self.repository_root / candidate
                return candidate.is_file()
        return False

    def _run(
        self,
        *arguments: str,
        input_bytes: bytes | None = None,
        check: bool = True,
        timeout: int = 120,
    ) -> subprocess.CompletedProcess[bytes]:
        try:
            return subprocess.run(
                ["git", "-C", str(self.repository_root), *arguments],
                input=input_bytes,
                check=check,
                capture_output=True,
                timeout=timeout,
            )
        except (FileNotFoundError, subprocess.CalledProcessError, subprocess.TimeoutExpired) as exc:
            raise WorkspaceError(f"Git command failed: {' '.join(arguments)}") from exc

    def _text(self, *arguments: str) -> str:
        return self._run(*arguments).stdout.decode("utf-8", errors="replace").strip()

    def list_refs(self) -> tuple[GitRef, ...]:
        ref_format = (
            "%(refname)%00%(objecttype)%00%(objectname)%00"
            "%(*objecttype)%00%(*objectname)%00%(symref)%1e"
        )
        raw = self._run(
            "for-each-ref",
            f"--format={ref_format}",
            "refs/heads",
            "refs/remotes",
            "refs/tags",
        ).stdout
        refs: list[GitRef] = []
        skipped: list[str] = []
        for record in raw.split(b"\x1e"):
            decoded = record.strip(b"\r\n").decode("utf-8", errors="replace")
            if not decoded:
                continue
            fields = decoded.split("\x00")
            if len(fields) != 6:
                raise WorkspaceError("Unexpected batched ref format")
            name, object_type, object_hash, peeled_type, peeled_hash, symref = fields
            if symref:
                # 跳过 refs/remotes/*/HEAD 等符号指针, 避免重复引入非独立分支引用
                continue
            if object_type == "tag":
                if peeled_type != "commit" or not peeled_hash:
                    skipped.append(name)
                    continue
                commit_hash = peeled_hash
            else:
                if object_type != "commit" or not object_hash:
                    skipped.append(name)
                    continue
                commit_hash = object_hash
            if name.startswith("refs/tags/"):
                ref_type = "TAG"
            elif name.startswith("refs/remotes/"):
                ref_type = "REMOTE"
            else:
                ref_type = "HEAD"
            refs.append(GitRef(name=name, commit_hash=commit_hash, ref_type=ref_type))
        self._skipped_non_commit_refs = tuple(skipped)
        return tuple(refs)

    def list_commit_hashes(self) -> tuple[str, ...]:
        result = self._run("rev-list", "--all", "--topo-order", "--reverse", check=False)
        if result.returncode not in (0, 128):
            raise WorkspaceError("Unable to enumerate Git commits")
        output = result.stdout.decode("ascii", errors="replace").strip()
        return tuple(output.splitlines()) if output else ()

    def reachable_commits(self, ref_name: str) -> frozenset[str]:
        return frozenset(self._rev_list(ref_name))

    def first_release_tags(self, commit_hashes: Iterable[str]) -> dict[str, str]:
        """利用单次内存父图 + 时间升序剪枝 DFS 定位每个提交最早所属的发布 Tag."""
        wanted = set(commit_hashes)
        if not wanted:
            return {}
        tag_refs = [git_ref for git_ref in self.list_refs() if git_ref.ref_type == "TAG"]
        if not tag_refs:
            return {}
        release_times = self.release_times()
        ordered_tags = sorted(
            tag_refs,
            key=lambda ref: (
                release_times.get(ref.name, datetime.max.replace(tzinfo=UTC)),
                ref.name,
            ),
        )
        parent_graph = self._parent_graph("--all")
        visited: set[str] = set()
        release_tags: dict[str, str] = {}
        for tag_ref in ordered_tags:
            if tag_ref.commit_hash in visited:
                continue
            stack = [tag_ref.commit_hash]
            while stack:
                commit_hash = stack.pop()
                if commit_hash in visited:
                    continue
                visited.add(commit_hash)
                if commit_hash in wanted:
                    release_tags[commit_hash] = tag_ref.name
                parents = parent_graph.get(commit_hash)
                if parents:
                    stack.extend(parents)
            if len(release_tags) == len(wanted):
                break
        return release_tags

    def release_times(self) -> dict[str, datetime]:
        raw = self._run(
            "for-each-ref",
            "--format=%(refname)%00%(creatordate:iso-strict)%1e",
            "refs/tags",
        ).stdout
        result: dict[str, datetime] = {}
        for record in raw.split(b"\x1e"):
            decoded = record.strip(b"\r\n").decode("utf-8", errors="replace")
            if not decoded:
                continue
            ref_name, created_at = decoded.split("\x00", maxsplit=1)
            if created_at:
                result[ref_name] = datetime.fromisoformat(created_at)
        return result

    def integration_times(
        self, ref_name: str
    ) -> dict[str, tuple[datetime, datetime | None]]:
        graph = self._parent_graph("--all")
        mainline = self._parent_graph("--first-parent", "--reverse", ref_name)
        if not mainline:
            return {}
        metadata = self._read_metadata(tuple(mainline))
        assigned: set[str] = set()
        result: dict[str, tuple[datetime, datetime | None]] = {}
        for anchor, anchor_parents in mainline.items():
            committed_at = datetime.fromisoformat(metadata[anchor][7])
            merged_at = committed_at if len(anchor_parents) > 1 else None
            stack = [anchor]
            while stack:
                commit_hash = stack.pop()
                if commit_hash in assigned:
                    continue
                assigned.add(commit_hash)
                result[commit_hash] = (committed_at, merged_at)
                stack.extend(graph.get(commit_hash, ()))
        return result

    def _parent_graph(self, *arguments: str) -> dict[str, tuple[str, ...]]:
        raw = self._run("rev-list", "--parents", *arguments, check=False)
        if raw.returncode not in (0, 128):
            raise WorkspaceError("Unable to enumerate Git parent graph")
        graph: dict[str, tuple[str, ...]] = {}
        for line in raw.stdout.decode("ascii", errors="replace").splitlines():
            fields = line.split()
            if fields:
                graph[fields[0]] = tuple(fields[1:])
        return graph

    def _rev_list(self, ref_name: str) -> tuple[str, ...]:
        result = self._run("rev-list", ref_name, check=False)
        if result.returncode not in (0, 128):
            raise WorkspaceError(f"Unable to enumerate commits for {ref_name}")
        output = result.stdout.decode("ascii", errors="replace").strip()
        return tuple(output.splitlines()) if output else ()

    def read_commits(self, commit_hashes: Iterable[str]) -> tuple[GitCommit, ...]:
        hashes = tuple(commit_hashes)
        if not hashes:
            return ()
        metadata, changes_by_commit = self._read_metadata_and_changes(hashes)
        unique_authors = {
            (fields[2], fields[3])
            for fields in metadata.values()
        }
        self._prime_mailmap_cache(unique_authors)
        patch_ids = self._patch_ids(hashes)
        return tuple(
            self._build_commit(
                metadata[commit_hash],
                changes=changes_by_commit.get(commit_hash, ()),
                patch_id=patch_ids.get(commit_hash),
            )
            for commit_hash in hashes
        )

    def read_commit(self, commit_hash: str) -> GitCommit:
        return self.read_commits((commit_hash,))[0]

    def _read_metadata_and_changes(
        self,
        hashes: tuple[str, ...],
    ) -> tuple[dict[str, tuple[str, ...]], dict[str, tuple[GitFileChange, ...]]]:
        """单次批量流式调用 `git log --raw --numstat -M -z`, 零 blob 解压提取元数据与文件变更."""
        metadata: dict[str, tuple[str, ...]] = {}
        changes_by_commit: dict[str, tuple[GitFileChange, ...]] = {}
        for start in range(0, len(hashes), _BATCH_SIZE):
            batch = hashes[start : start + _BATCH_SIZE]
            stdin_payload = ("\n".join(batch) + "\n").encode("ascii")
            raw = self._run(
                "log",
                "--no-walk=unsorted",
                "--stdin",
                "--root",
                "--raw",
                "--numstat",
                "-M",
                "-z",
                f"--format={_BATCHED_LOG_FORMAT}",
                input_bytes=stdin_payload,
            ).stdout
            for chunk in raw.split(_COMMIT_MARKER):
                if not chunk:
                    continue
                header_bytes, sep, diff_bytes = chunk.partition(_HEADER_END)
                if not sep:
                    continue
                decoded_header = header_bytes.decode("utf-8", errors="replace")
                fields = tuple(decoded_header.split("\x00", maxsplit=10))
                if len(fields) != 11:
                    raise WorkspaceError("Unexpected batched commit metadata format")
                commit_hash = fields[0]
                metadata[commit_hash] = fields
                changes_by_commit[commit_hash] = _parse_raw_and_numstat_z(diff_bytes)

        missing = set(hashes).difference(metadata)
        if missing:
            raise WorkspaceError(f"Missing commit metadata for {len(missing)} commits")
        return metadata, changes_by_commit

    def _read_metadata(self, hashes: tuple[str, ...]) -> dict[str, tuple[str, ...]]:
        metadata: dict[str, tuple[str, ...]] = {}
        if not hashes:
            return metadata
        commit_format = (
            "%H%x00%P%x00%an%x00%ae%x00%cn%x00%ce%x00%aI%x00%cI%x00"
            "%T%x00%s%x00%b%x1e"
        )
        for start in range(0, len(hashes), _BATCH_SIZE):
            batch = hashes[start : start + _BATCH_SIZE]
            stdin_payload = ("\n".join(batch) + "\n").encode("ascii")
            raw = self._run(
                "log",
                "--no-walk=unsorted",
                "--stdin",
                "-s",
                f"--format={commit_format}",
                input_bytes=stdin_payload,
            ).stdout
            for record in raw.split(b"\x1e"):
                decoded = record.lstrip(b"\r\n").decode("utf-8", errors="replace")
                if not decoded.strip():
                    continue
                fields = tuple(decoded.split("\x00", maxsplit=10))
                if len(fields) != 11:
                    raise WorkspaceError("Unexpected batched commit metadata format")
                metadata[fields[0]] = fields
        missing = set(hashes).difference(metadata)
        if missing:
            raise WorkspaceError(f"Missing commit metadata for {len(missing)} commits")
        return metadata

    def _build_commit(
        self,
        fields: tuple[str, ...],
        *,
        changes: tuple[GitFileChange, ...] | None,
        patch_id: str | None,
    ) -> GitCommit:
        if len(fields) != 11:
            raise WorkspaceError("Unexpected commit metadata format")

        canonical_name, canonical_email, source, confirmed = self._resolve_mailmap(
            fields[2], fields[3]
        )
        body = fields[10].rstrip("\n")
        revert_match = REVERT_PATTERN.search(body)
        return GitCommit(
            hash=fields[0],
            parents=tuple(fields[1].split()) if fields[1] else (),
            author=GitIdentity(
                name=fields[2],
                email=fields[3],
                canonical_name=canonical_name,
                canonical_email=canonical_email,
                source=source,
                confirmed=confirmed,
            ),
            committer_name=fields[4],
            committer_email=fields[5],
            authored_at=datetime.fromisoformat(fields[6]),
            committed_at=datetime.fromisoformat(fields[7]),
            tree_hash=fields[8],
            subject=fields[9],
            body=body,
            patch_id=patch_id,
            changes=changes if changes is not None else self._file_changes(fields[0]),
            reverts_hash=revert_match.group(1) if revert_match else None,
        )

    def _prime_mailmap_cache(self, authors: Iterable[tuple[str, str]]) -> None:
        """通过单次 `git check-mailmap --stdin` 批量解析所有未缓存作者身份."""
        pending: list[tuple[str, str]] = []
        seen: set[tuple[str, str]] = set()
        for name, email in authors:
            key = (name, email.lower())
            if key not in self._mailmap_cache and key not in seen:
                seen.add(key)
                pending.append((name, email))
        if not pending:
            return
        stdin_lines = "".join(f"{name} <{email}>\n" for name, email in pending).encode("utf-8")
        result = self._run("check-mailmap", "--stdin", input_bytes=stdin_lines, check=False)
        if result.returncode != 0:
            for name, email in pending:
                self._mailmap_cache[(name, email.lower())] = (
                    name,
                    email.lower(),
                    "EXACT_EMAIL",
                    False,
                )
            return
        output_lines = result.stdout.decode("utf-8", errors="replace").splitlines()
        if len(output_lines) != len(pending):
            # 若输入含异常换行导致行数不齐, 回退到逐条解析保证正确性
            for name, email in pending:
                self._resolve_mailmap(name, email)
            return
        for (name, email), mapped in zip(pending, output_lines, strict=True):
            self._mailmap_cache[(name, email.lower())] = _parse_mailmap_line(
                name, email, mapped.strip()
            )

    def _resolve_mailmap(self, name: str, email: str) -> tuple[str, str, str, bool]:
        cache_key = (name, email.lower())
        cached = self._mailmap_cache.get(cache_key)
        if cached is not None:
            return cached
        result = self._run("check-mailmap", f"{name} <{email}>", check=False)
        if result.returncode != 0:
            resolved = (name, email.lower(), "EXACT_EMAIL", False)
            self._mailmap_cache[cache_key] = resolved
            return resolved
        mapped = result.stdout.decode("utf-8", errors="replace").strip()
        resolved = _parse_mailmap_line(name, email, mapped)
        self._mailmap_cache[cache_key] = resolved
        return resolved

    def _file_changes(self, commit_hash: str) -> tuple[GitFileChange, ...]:
        raw = self._run(
            "diff-tree",
            "--root",
            "--no-commit-id",
            "-r",
            "-M",
            "--raw",
            "--numstat",
            "-z",
            commit_hash,
        ).stdout
        return _parse_raw_and_numstat_z(raw)

    def _patch_ids(self, hashes: tuple[str, ...]) -> dict[str, str]:
        """以流式管道连接 `git log -p` 与 `git patch-id --stable`, 消除大 diff 内存峰值."""
        patch_ids: dict[str, str] = {}
        if not hashes:
            return patch_ids
        for start in range(0, len(hashes), _BATCH_SIZE):
            batch = hashes[start : start + _BATCH_SIZE]
            stdin_payload = ("\n".join(batch) + "\n").encode("ascii")
            try:
                diff_proc = subprocess.Popen(
                    [
                        "git",
                        "-C",
                        str(self.repository_root),
                        "log",
                        "--no-walk=unsorted",
                        "--stdin",
                        "--root",
                        "-p",
                        "--binary",
                        "--pretty=format:commit %H",
                    ],
                    stdin=subprocess.PIPE,
                    stdout=subprocess.PIPE,
                    stderr=subprocess.PIPE,
                )
                patch_proc = subprocess.Popen(
                    ["git", "-C", str(self.repository_root), "patch-id", "--stable"],
                    stdin=diff_proc.stdout,
                    stdout=subprocess.PIPE,
                    stderr=subprocess.PIPE,
                )
            except OSError as exc:
                raise WorkspaceError("Unable to calculate stable patch IDs") from exc

            assert diff_proc.stdin is not None
            assert diff_proc.stdout is not None
            diff_proc.stdout.close()

            def _feed_hashes(pipe: object = diff_proc.stdin, data: bytes = stdin_payload) -> None:
                try:
                    pipe.write(data)  # type: ignore[attr-defined]
                except BrokenPipeError:
                    pass
                finally:
                    with contextlib.suppress(OSError):
                        pipe.close()  # type: ignore[attr-defined]

            feeder = threading.Thread(target=_feed_hashes, daemon=True)
            feeder.start()
            try:
                patch_stdout, _ = patch_proc.communicate(timeout=180)
                diff_proc.wait(timeout=60)
                feeder.join(timeout=5)
            except subprocess.TimeoutExpired as exc:
                diff_proc.kill()
                patch_proc.kill()
                raise WorkspaceError("Timed out calculating stable patch IDs") from exc

            if diff_proc.returncode != 0 or patch_proc.returncode != 0:
                raise WorkspaceError("Unable to calculate stable patch IDs")
            for line in patch_stdout.decode("ascii", errors="replace").splitlines():
                fields = line.split()
                if len(fields) == 2:
                    patch_ids[fields[1]] = fields[0]
        return patch_ids

    def is_ancestor(self, commit_hash: str, ref_name: str) -> bool:
        result = self._run("merge-base", "--is-ancestor", commit_hash, ref_name, check=False)
        if result.returncode not in (0, 1, 128):
            raise WorkspaceError(f"Unable to evaluate reachability for {commit_hash}")
        return result.returncode == 0

    def tags_containing(self, commit_hash: str) -> tuple[str, ...]:
        output = self._text("tag", "--contains", commit_hash)
        return tuple(f"refs/tags/{tag}" for tag in output.splitlines() if tag)

    def list_tags_ordered(self) -> tuple[tuple[str, datetime | None], ...]:
        """按创建时间升序返回仓库中的 tag 列表((short_name, creatordate))."""
        release_times = self.release_times()
        tag_refs = [ref.name for ref in self.list_refs() if ref.ref_type == "TAG"]
        ordered = sorted(
            tag_refs,
            key=lambda ref_name: (
                release_times.get(ref_name, datetime.max.replace(tzinfo=UTC)),
                ref_name,
            ),
        )
        return tuple(
            (ref_name.removeprefix("refs/tags/"), release_times.get(ref_name))
            for ref_name in ordered
        )

    def commits_in_range(
        self,
        since_ref: str | None,
        until_ref: str,
    ) -> frozenset[str]:
        """返回 since_ref..until_ref (或 until_ref 全部可达) 的提交哈希集合."""
        rev_spec = f"{since_ref}..{until_ref}" if since_ref else until_ref
        result = self._run("rev-list", rev_spec, check=False)
        if result.returncode != 0:
            raise WorkspaceError(f"Unable to resolve Git revision range: {rev_spec}")
        lines = result.stdout.decode("ascii", errors="replace").splitlines()
        return frozenset(line.strip() for line in lines if line.strip())


def _parse_mailmap_line(name: str, email: str, mapped: str) -> tuple[str, str, str, bool]:
    match = re.fullmatch(r"(.*) <([^>]+)>", mapped)
    if not match:
        return (name, email.lower(), "EXACT_EMAIL", False)
    canonical_name, canonical_email = match.group(1), match.group(2).lower()
    changed = canonical_name != name or canonical_email != email.lower()
    return (
        canonical_name,
        canonical_email,
        "MAILMAP" if changed else "EXACT_EMAIL",
        changed,
    )


def _parse_raw_and_numstat_z(diff_bytes: bytes) -> tuple[GitFileChange, ...]:
    """解析 `git log/diff-tree --raw --numstat -M -z` 输出, 识别二进制与 160000 Gitlink."""
    stripped = diff_bytes.lstrip(b"\r\n\x00")
    if not stripped:
        return ()
    tokens = stripped.split(b"\x00")
    raw_entries: list[tuple[str, str, str, str | None, str | None]] = []
    numstats: dict[tuple[str | None, str], tuple[int, int, bool]] = {}

    index = 0
    total = len(tokens)
    while index < total:
        token = tokens[index]
        if not token:
            index += 1
            continue
        cleaned = token.lstrip(b"\r\n")
        if cleaned.startswith(b":"):
            parts = cleaned[1:].decode("ascii", errors="replace").split()
            if len(parts) < 5:
                index += 1
                continue
            a_mode, b_mode, status = parts[0], parts[1], parts[4]
            code = status[0]
            if code in {"R", "C"}:
                if index + 2 >= total:
                    break
                old_path: str | None = tokens[index + 1].decode("utf-8", errors="replace")
                new_path: str | None = tokens[index + 2].decode("utf-8", errors="replace")
                index += 3
            else:
                if index + 1 >= total:
                    break
                path = tokens[index + 1].decode("utf-8", errors="replace")
                old_path = None if code == "A" else path
                new_path = None if code == "D" else path
                index += 2
            raw_entries.append((a_mode, b_mode, code, old_path, new_path))
        elif b"\t" in cleaned:
            decoded = cleaned.decode("utf-8", errors="replace")
            parts = decoded.split("\t", maxsplit=2)
            if len(parts) == 3:
                added, deleted, path_part = parts
                is_binary = added == "-" or deleted == "-"
                insertions = 0 if is_binary else int(added)
                deletions = 0 if is_binary else int(deleted)
                if path_part == "":
                    if index + 2 >= total:
                        break
                    old_p = tokens[index + 1].decode("utf-8", errors="replace")
                    new_p = tokens[index + 2].decode("utf-8", errors="replace")
                    numstats[(old_p, new_p)] = (insertions, deletions, is_binary)
                    index += 3
                else:
                    numstats[(None, path_part)] = (insertions, deletions, is_binary)
                    index += 1
            else:
                index += 1
        else:
            index += 1

    changes: list[GitFileChange] = []
    for a_mode, b_mode, code, old_path, new_path in raw_entries:
        if code in {"R", "C"} and old_path is not None and new_path is not None:
            insertions, deletions, is_binary = numstats.get((old_path, new_path), (0, 0, False))
        else:
            stat_path = new_path or old_path or ""
            insertions, deletions, is_binary = numstats.get((None, stat_path), (0, 0, False))
        if "160000" in (a_mode, b_mode):
            is_binary = True
        changes.append(
            GitFileChange(
                old_path=old_path,
                new_path=new_path,
                change_type=_CHANGE_TYPE_MAP.get(code, "MODIFY"),
                is_binary=is_binary,
                insertions=insertions,
                deletions=deletions,
            )
        )
    return tuple(changes)
