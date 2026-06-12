from __future__ import annotations

from typing import Any, Sequence, TypeVar

from sqlalchemy import delete as sa_delete
from sqlalchemy import inspect
from sqlalchemy import select as sa_select
from sqlalchemy.sql.dml import UpdateBase
from sqlalchemy.sql.selectable import Select as SQLASelect
from sqlmodel import Session, SQLModel
from sqlmodel.sql.expression import Select, SelectOfScalar

T = TypeVar("T")


class RemoteUnavailable(Exception):
    """Raised when remote database is unavailable."""

    pass


class MirroredCache:
    """
    A mirrored database cache that maintains consistency between remote and local databases.

    - Reads query the local cache only
    - Writes go to remote first, then mirror to local (ensuring integrity)
    - If remote write fails, local is never written
    """

    def __init__(self, remote_engine, local_engine):
        self.remote_engine = remote_engine
        self.local_engine = local_engine
        self._remote_down = False

    def set_remote_down(self, down: bool = True):
        """Toggle simulated remote failure for demo purposes."""
        self._remote_down = down

    def _guard_remote(self):
        """Check if remote is available; raise if down."""
        if self._remote_down:
            raise RemoteUnavailable("Remote database unavailable")

    def _copy_instance_data(self, instance: SQLModel) -> dict[str, Any]:
        """Extract all column values from a SQLModel instance."""
        mapper = inspect(instance)
        return {col.key: getattr(instance, col.key) for col in mapper.mapper.columns}

    def sync(self, *models: type[SQLModel]) -> dict[str, int]:
        """
        Copy all rows from remote to local for the given models.
        Returns dict mapping model name -> row count.
        """
        from sqlmodel import SQLModel as BaseModel

        BaseModel.metadata.create_all(self.local_engine)

        results = {}

        with Session(self.local_engine) as local_session:
            for model in models:
                with Session(self.remote_engine) as remote_session:
                    remote_rows = remote_session.exec(sa_select(model)).scalars().all()

                local_session.exec(sa_delete(model))

                for remote_row in remote_rows:
                    data = self._copy_instance_data(remote_row)
                    local_session.add(model(**data))

                local_session.commit()
                results[model.__name__] = len(remote_rows)

        return results

    def status(self, *models: type[SQLModel]) -> dict[str, Any]:
        """
        Get cache status for the given models.
        Returns remote/local counts and whether they're in sync.
        """
        model_status = {}

        for model in models:
            with Session(self.remote_engine) as remote_session:
                remote_count = len(
                    remote_session.exec(sa_select(model)).scalars().all()
                )

            with Session(self.local_engine) as local_session:
                local_count = len(local_session.exec(sa_select(model)).scalars().all())

            model_status[model.__name__] = {
                "remote_count": remote_count,
                "local_count": local_count,
                "in_sync": remote_count == local_count,
            }

        if len(models) == 1:
            return model_status[models[0].__name__]

        return model_status

    def select_one[T: SQLModel](self, statement: Select[T] | SelectOfScalar[T]) -> T:
        """Execute SELECT against local cache, return exactly one result."""
        with Session(self.local_engine) as session:
            result = session.exec(statement)
            # Check if result has scalars() method - Select returns TupleResult, SelectOfScalar returns ScalarResult
            if hasattr(result, "scalars"):
                return result.scalars().one()  # type: ignore[union-attr]
            return result.one()  # type: ignore[return-value]

    def select_one_or_none[T: SQLModel](self, statement: Select[T] | SelectOfScalar[T]) -> T | None:
        """Execute SELECT against local cache, return one result or None."""
        with Session(self.local_engine) as session:
            result = session.exec(statement)
            if hasattr(result, "scalars"):
                return result.scalars().one_or_none()  # type: ignore[union-attr]
            return result.one_or_none()  # type: ignore[return-value]

    def select_all[T: SQLModel](
        self, statement: Select[T] | SelectOfScalar[T]
    ) -> Sequence[T]:
        """Execute SELECT against local cache, return all results."""
        with Session(self.local_engine) as session:
            result = session.exec(statement)
            if hasattr(result, "scalars"):
                return result.scalars().all()  # type: ignore[union-attr]
            return result.all()  # type: ignore[return-value]

    def get[T: SQLModel](self, model: type[T], ident: Any) -> T | None:
        """Get instance by primary key from local cache."""
        with Session(self.local_engine) as session:
            return session.get(model, ident)

    def add[T: SQLModel](self, instance: T) -> T:
        """
        Add instance to both databases (remote-first).
        Returns a fresh detached copy with the generated PK.
        """
        self._guard_remote()

        data = self._copy_instance_data(instance)
        ModelClass = instance.__class__

        with Session(self.remote_engine, expire_on_commit=False) as remote_session:
            remote_instance = ModelClass(**data)
            remote_session.add(remote_instance)
            remote_session.commit()
            remote_session.refresh(remote_instance)

            mirrored_data = self._copy_instance_data(remote_instance)

        with Session(self.local_engine, expire_on_commit=False) as local_session:
            local_instance = ModelClass(**mirrored_data)
            local_session.add(local_instance)
            local_session.commit()
            local_session.refresh(local_instance)

            result_data = self._copy_instance_data(local_instance)

        return ModelClass(**result_data)

    def add_all[T: SQLModel](self, instances: Sequence[T]) -> Sequence[T]:
        """
        Add multiple instances to both databases (remote-first).
        Returns fresh detached copies with generated PKs.
        """
        self._guard_remote()

        if not instances:
            return []

        model_class = instances[0].__class__

        with Session(self.remote_engine, expire_on_commit=False) as remote_session:
            remote_instances = []
            for inst in instances:
                data = self._copy_instance_data(inst)
                remote_inst = model_class(**data)
                remote_session.add(remote_inst)
                remote_instances.append(remote_inst)

            remote_session.commit()

            for remote_inst in remote_instances:
                remote_session.refresh(remote_inst)

            mirrored_data_list = [
                self._copy_instance_data(ri) for ri in remote_instances
            ]

        with Session(self.local_engine, expire_on_commit=False) as local_session:
            local_instances = []
            for mirrored_data in mirrored_data_list:
                local_inst = model_class(**mirrored_data)
                local_session.add(local_inst)
                local_instances.append(local_inst)

            local_session.commit()

            for local_inst in local_instances:
                local_session.refresh(local_inst)

            result_data_list = [self._copy_instance_data(li) for li in local_instances]

        return [model_class(**rd) for rd in result_data_list]

    def delete(self, instance: SQLModel) -> None:
        """Delete instance from both databases by primary key (remote-first)."""
        self._guard_remote()

        mapper = inspect(instance.__class__)
        pk_cols = [col.key for col in mapper.primary_key]
        pk_values = tuple(getattr(instance, pk) for pk in pk_cols)

        if len(pk_values) == 1:
            pk_values = pk_values[0]

        with Session(self.remote_engine) as remote_session:
            remote_instance = remote_session.get(instance.__class__, pk_values)
            if remote_instance:
                remote_session.delete(remote_instance)
                remote_session.commit()

        with Session(self.local_engine) as local_session:
            local_instance = local_session.get(instance.__class__, pk_values)
            if local_instance:
                local_session.delete(local_instance)
                local_session.commit()

    def execute(self, statement):
        """
        Read/write-aware execute:
        - SELECT statements run against local cache and return results
        - UPDATE/DELETE/INSERT run remote-first then local (no return value)
        """
        if isinstance(statement, (Select, SelectOfScalar, SQLASelect)):
            with Session(self.local_engine) as session:
                result = session.exec(statement)
                if hasattr(result, "scalars"):
                    return result.scalars().all()  # type: ignore[union-attr]
                return result.all()  # type: ignore[return-value]

        elif isinstance(statement, UpdateBase):
            self._guard_remote()

            with Session(self.remote_engine) as remote_session:
                remote_session.exec(statement)
                remote_session.commit()

            with Session(self.local_engine) as local_session:
                local_session.exec(statement)
                local_session.commit()

            return None

        else:
            raise ValueError(f"Unsupported statement type: {type(statement)}")
