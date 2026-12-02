from __future__ import annotations

import json
from collections.abc import Iterable
from datetime import UTC, datetime
from typing import Any
from uuid import NAMESPACE_URL, uuid5

from sqlalchemy import Connection, delete, func, insert, select, update
from sqlalchemy.dialects.sqlite import insert as sqlite_insert

from git_contribution_analyzer.adapters.storage.sqlite.database import create_database_engine
from git_contribution_analyzer.adapters.storage.sqlite.identity_merge import reassign_alias
from git_contribution_analyzer.adapters.storage.sqlite.models import (
    commit_delivery,
    commit_parents,
    commits,
    file_changes,
    identity_aliases,
    identity_merge_events,
    persons,
    refs,
    repositories,
)
from git_contribution_analyzer.domain.errors import WorkspaceError
from git_contribution_analyzer.domain.models.git_history import (
    CommitDelivery,
    GitCommit,
    GitIdentity,
    GitRef,
)


class SqliteGitIndexStore:
    def __init__(self, database_path: Any, repository_root: str) -> None:
        self.database_path = database_path
        self.repository_root = repository_root

    def _repository_id(self, connection: Connection) -> str:
        repository_id = connection.execute(
            select(repositories.c.id).where(repositories.c.root_path == self.repository_root)
        ).scalar_one_or_none()
        if repository_id is None:
            raise WorkspaceError(f"Repository is not registered: {self.repository_root}")
        return str(repository_id)

    def existing_commit_hashes(self) -> set[str]:
        engine = create_database_engine(self.database_path)
        try:
            with engine.connect() as connection:
                repository_id = self._repository_id(connection)
                return set(
                    connection.execute(
                        select(commits.c.hash).where(commits.c.repository_id == repository_id)
                    ).scalars()
                )
        finally:
            engine.dispose()

    def write_index(
        self,
        git_refs: Iterable[GitRef],
        git_commits: Iterable[GitCommit],
        deliveries: Iterable[CommitDelivery],
        *,
        clear_existing: bool,
        default_branch: str | None = None,
    ) -> None:
        engine = create_database_engine(self.database_path)
        try:
            with engine.begin() as connection:
                repository_id = self._repository_id(connection)
                if default_branch is not None:
                    connection.execute(
                        update(repositories)
                        .where(repositories.c.id == repository_id)
                        .values(default_branch=default_branch, updated_at=datetime.now(UTC))
                    )
                if clear_existing:
                    self._clear(connection, repository_id)
                protected_alias_ids = self._active_moved_alias_ids(
                    connection, repository_id
                )
                self._replace_refs(connection, repository_id, git_refs)
                self._insert_commits_batch(
                    connection,
                    repository_id,
                    list(git_commits),
                    protected_alias_ids,
                    clear_existing=clear_existing,
                )
                self._replace_delivery(connection, repository_id, deliveries)
        except Exception as exc:
            if isinstance(exc, WorkspaceError):
                raise
            raise WorkspaceError("Unable to persist Git index") from exc
        finally:
            engine.dispose()

    def _clear(self, connection: Connection, repository_id: str) -> None:
        indexed_tables = (
            commit_delivery,
            file_changes,
            commit_parents,
            commits,
            refs,
        )
        for table in indexed_tables:
            connection.execute(delete(table).where(table.c.repository_id == repository_id))

    def _active_moved_alias_ids(
        self,
        connection: Connection,
        repository_id: str,
    ) -> set[str]:
        rows = connection.execute(
            select(identity_merge_events.c.moved_alias_ids_json).where(
                identity_merge_events.c.repository_id == repository_id,
                identity_merge_events.c.status == "ACTIVE",
            )
        ).scalars()
        return {
            str(alias_id)
            for payload in rows
            for alias_id in json.loads(str(payload))
        }

    def _replace_refs(
        self,
        connection: Connection,
        repository_id: str,
        git_refs: Iterable[GitRef],
    ) -> None:
        connection.execute(
            update(refs).where(refs.c.repository_id == repository_id).values(active=False)
        )
        for git_ref in git_refs:
            statement = sqlite_insert(refs).values(
                repository_id=repository_id,
                ref_name=git_ref.name,
                commit_hash=git_ref.commit_hash,
                ref_type=git_ref.ref_type,
                active=True,
                observed_at=datetime.now(UTC),
            )
            connection.execute(
                statement.on_conflict_do_update(
                    index_elements=[refs.c.repository_id, refs.c.ref_name],
                    set_={
                        "commit_hash": git_ref.commit_hash,
                        "ref_type": git_ref.ref_type,
                        "active": True,
                        "observed_at": datetime.now(UTC),
                    },
                )
            )

    def _insert_commits_batch(
        self,
        connection: Connection,
        repository_id: str,
        commit_list: list[GitCommit],
        protected_alias_ids: set[str],
        *,
        clear_existing: bool,
    ) -> None:
        if not commit_list:
            return
        existing_hashes: set[str] = set()
        if not clear_existing:
            candidate_hashes = [commit.hash for commit in commit_list]
            for start in range(0, len(candidate_hashes), 500):
                chunk = candidate_hashes[start : start + 500]
                existing_hashes.update(
                    connection.execute(
                        select(commits.c.hash).where(
                            commits.c.repository_id == repository_id,
                            commits.c.hash.in_(chunk),
                        )
                    ).scalars()
                )

        alias_cache: dict[tuple[str, str], str] = {}
        person_cache: dict[str, str] = {}
        commit_rows: list[dict[str, Any]] = []
        parent_rows: list[dict[str, Any]] = []
        change_rows: list[dict[str, Any]] = []
        seen_batch: set[str] = set()

        for commit in commit_list:
            if commit.hash in existing_hashes or commit.hash in seen_batch:
                continue
            seen_batch.add(commit.hash)
            alias_key = (commit.author.name, commit.author.email.lower())
            alias_id = alias_cache.get(alias_key)
            if alias_id is None:
                alias_id = self._resolve_alias(
                    connection,
                    repository_id,
                    commit.author,
                    protected_alias_ids,
                    person_cache=person_cache,
                )
                alias_cache[alias_key] = alias_id

            commit_rows.append(
                {
                    "repository_id": repository_id,
                    "hash": commit.hash,
                    "author_alias_id": alias_id,
                    "committer_name": commit.committer_name,
                    "committer_email": commit.committer_email,
                    "authored_at": commit.authored_at.astimezone(UTC),
                    "committed_at": commit.committed_at.astimezone(UTC),
                    "subject": commit.subject,
                    "body": commit.body,
                    "is_merge": commit.is_merge,
                    "tree_hash": commit.tree_hash,
                    "patch_id": commit.patch_id,
                    "reverts_hash": commit.reverts_hash,
                    "insertions": commit.insertions,
                    "deletions": commit.deletions,
                    "files_changed": len(commit.changes),
                }
            )
            for parent_index, parent_hash in enumerate(commit.parents):
                parent_rows.append(
                    {
                        "repository_id": repository_id,
                        "commit_hash": commit.hash,
                        "parent_index": parent_index,
                        "parent_hash": parent_hash,
                    }
                )
            for change in commit.changes:
                change_rows.append(
                    {
                        "repository_id": repository_id,
                        "commit_hash": commit.hash,
                        "old_path": change.old_path,
                        "new_path": change.new_path,
                        "change_type": change.change_type,
                        "is_binary": change.is_binary,
                        "is_excluded": False,
                        "insertions": change.insertions,
                        "deletions": change.deletions,
                    }
                )

        for start in range(0, len(commit_rows), 500):
            connection.execute(insert(commits), commit_rows[start : start + 500])
        for start in range(0, len(parent_rows), 1000):
            connection.execute(insert(commit_parents), parent_rows[start : start + 1000])
        for start in range(0, len(change_rows), 1000):
            connection.execute(insert(file_changes), change_rows[start : start + 1000])

    def _resolve_alias(
        self,
        connection: Connection,
        repository_id: str,
        identity: GitIdentity,
        protected_alias_ids: set[str],
        *,
        person_cache: dict[str, str] | None = None,
    ) -> str:
        alias_id = str(
            uuid5(
                NAMESPACE_URL,
                f"{repository_id}:alias:{identity.name}:{identity.email.lower()}",
            )
        )
        canonical_email_lower = identity.canonical_email.lower()
        person_id = person_cache.get(canonical_email_lower) if person_cache is not None else None
        if person_id is None:
            candidate_person_id = str(
                uuid5(
                    NAMESPACE_URL,
                    f"{repository_id}:person:{canonical_email_lower}",
                )
            )
            person_statement = sqlite_insert(persons).values(
                id=candidate_person_id,
                repository_id=repository_id,
                canonical_name=identity.canonical_name,
                canonical_email=canonical_email_lower,
                kind="HUMAN",
                confirmed=identity.confirmed,
            )
            connection.execute(
                person_statement.on_conflict_do_update(
                    index_elements=[persons.c.repository_id, persons.c.canonical_email],
                    set_={"confirmed": persons.c.confirmed | identity.confirmed},
                )
            )
            person_id = str(
                connection.execute(
                    select(persons.c.id).where(
                        persons.c.repository_id == repository_id,
                        persons.c.canonical_email == canonical_email_lower,
                    )
                ).scalar_one()
            )
            if person_cache is not None:
                person_cache[canonical_email_lower] = person_id
        elif identity.confirmed:
            connection.execute(
                update(persons)
                .where(persons.c.id == person_id)
                .values(confirmed=True)
            )
        alias_statement = sqlite_insert(identity_aliases).values(
            id=alias_id,
            repository_id=repository_id,
            person_id=person_id,
            name=identity.name,
            email=identity.email,
            normalized_email=identity.email.lower(),
            source=identity.source,
            confidence=1.0 if identity.confirmed else 0.95,
            confirmed=identity.confirmed,
            rationale="Resolved by .mailmap" if identity.confirmed else "Exact normalized email",
        )
        alias_updates = {
            "source": identity.source,
            "confirmed": identity.confirmed,
        }
        if alias_id not in protected_alias_ids:
            alias_updates["person_id"] = person_id
        connection.execute(
            alias_statement.on_conflict_do_update(
                # Alias IDs normalize email case, so case-only Git author variants
                # must resolve through the same primary key as well. Active manual
                # mappings keep ownership while Git history is synchronized.
                index_elements=[identity_aliases.c.id],
                set_=alias_updates,
            )
        )
        return alias_id

    def _replace_delivery(
        self,
        connection: Connection,
        repository_id: str,
        deliveries: Iterable[CommitDelivery],
    ) -> None:
        connection.execute(
            delete(commit_delivery).where(commit_delivery.c.repository_id == repository_id)
        )
        values = [
            {
                "repository_id": repository_id,
                "commit_hash": delivery.commit_hash,
                "target_ref": delivery.target_ref,
                "status": delivery.status,
                "release_ref": delivery.release_ref,
                "related_commit_hash": delivery.related_commit_hash,
            }
            for delivery in deliveries
        ]
        for start in range(0, len(values), 1000):
            connection.execute(insert(commit_delivery), values[start : start + 1000])

    def relation_summaries(self) -> list[dict[str, Any]]:
        engine = create_database_engine(self.database_path)
        try:
            with engine.connect() as connection:
                repository_id = self._repository_id(connection)
                rows = connection.execute(
                    select(
                        commits.c.hash,
                        commits.c.patch_id,
                        commits.c.reverts_hash,
                    ).where(commits.c.repository_id == repository_id)
                ).mappings()
                return [dict(row) for row in rows]
        finally:
            engine.dispose()

    def stats(self) -> dict[str, int]:
        engine = create_database_engine(self.database_path)
        try:
            with engine.connect() as connection:
                repository_id = self._repository_id(connection)
                commit_count = connection.execute(
                    select(func.count()).select_from(commits).where(
                        commits.c.repository_id == repository_id
                    )
                ).scalar_one()
                identity_count = connection.execute(
                    select(func.count()).select_from(persons).where(
                        persons.c.repository_id == repository_id
                    )
                ).scalar_one()
                unresolved_count = connection.execute(
                    select(func.count()).select_from(persons).where(
                        persons.c.repository_id == repository_id,
                        persons.c.confirmed.is_(False),
                    )
                ).scalar_one()
                active_ref_count = connection.execute(
                    select(func.count()).select_from(refs).where(
                        refs.c.repository_id == repository_id,
                        refs.c.active.is_(True),
                    )
                ).scalar_one()
            return {
                "indexedCommits": int(commit_count),
                "identities": int(identity_count),
                "unresolvedIdentities": int(unresolved_count),
                "refs": int(active_ref_count),
            }
        finally:
            engine.dispose()

    def list_identities(self, *, unresolved_only: bool = False) -> list[dict[str, Any]]:
        engine = create_database_engine(self.database_path)
        try:
            with engine.connect() as connection:
                repository_id = self._repository_id(connection)
                statement = select(persons).where(persons.c.repository_id == repository_id)
                if unresolved_only:
                    statement = statement.where(persons.c.confirmed.is_(False))
                person_rows = connection.execute(statement).mappings().all()
                result: list[dict[str, Any]] = []
                for person in person_rows:
                    aliases = connection.execute(
                        select(identity_aliases).where(
                            identity_aliases.c.person_id == person["id"]
                        )
                    ).mappings()
                    result.append(
                        {
                            "id": person["id"],
                            "name": person["canonical_name"],
                            "email": person["canonical_email"],
                            "kind": person["kind"],
                            "confirmed": bool(person["confirmed"]),
                            "active": bool(person["active"]),
                            "mergedIntoPersonId": person["merged_into_person_id"],
                            "aliases": [
                                {
                                    "id": alias["id"],
                                    "name": alias["name"],
                                    "email": alias["email"],
                                    "source": alias["source"],
                                    "confirmed": bool(alias["confirmed"]),
                                }
                                for alias in aliases
                            ],
                        }
                    )
                return result
        finally:
            engine.dispose()

    def map_identity(
        self,
        *,
        name: str,
        email: str,
        person_name: str,
        person_email: str,
    ) -> dict[str, Any]:
        engine = create_database_engine(self.database_path)
        try:
            with engine.begin() as connection:
                repository_id = self._repository_id(connection)
                alias = connection.execute(
                    select(identity_aliases).where(
                        identity_aliases.c.repository_id == repository_id,
                        identity_aliases.c.name == name,
                        identity_aliases.c.email == email,
                    )
                ).mappings().one_or_none()
                if alias is None:
                    raise WorkspaceError(f"Identity alias not found: {name} <{email}>")
                person_id = str(
                    uuid5(
                        NAMESPACE_URL,
                        f"{repository_id}:person:{person_email.lower()}",
                    )
                )
                statement = sqlite_insert(persons).values(
                    id=person_id,
                    repository_id=repository_id,
                    canonical_name=person_name,
                    canonical_email=person_email.lower(),
                    kind="HUMAN",
                    confirmed=True,
                )
                connection.execute(
                    statement.on_conflict_do_update(
                        index_elements=[persons.c.repository_id, persons.c.canonical_email],
                        set_={"canonical_name": person_name, "confirmed": True},
                    )
                )
                person_id = str(
                    connection.execute(
                        select(persons.c.id).where(
                            persons.c.repository_id == repository_id,
                            persons.c.canonical_email == person_email.lower(),
                        )
                    ).scalar_one()
                )
                reassign_alias(
                    connection,
                    repository_id,
                    str(alias["id"]),
                    person_id,
                )
                connection.execute(
                    update(identity_aliases)
                    .where(identity_aliases.c.id == alias["id"])
                    .values(
                        source="MANUAL",
                        confidence=1.0,
                        confirmed=True,
                        rationale="Confirmed by user",
                    )
                )
                return {
                    "id": person_id,
                    "name": person_name,
                    "email": person_email.lower(),
                    "confirmed": True,
                }
        finally:
            engine.dispose()
