from __future__ import annotations

from contextlib import contextmanager
from typing import Any, Iterator

import mysql.connector


class MySQLConnectionFactory:
    def __init__(self, database_config: dict[str, Any]) -> None:
        self.database_config = database_config

    @contextmanager
    def get_connection(self) -> Iterator[mysql.connector.MySQLConnection]:
        # The project opens short-lived connections per DAO operation instead of
        # keeping a manual pool. That keeps the persistence layer explicit and
        # easy to follow for academic delivery.
        connection = mysql.connector.connect(
            host=self.database_config["host"],
            port=self.database_config["port"],
            user=self.database_config["user"],
            password=self.database_config["password"],
            database=self.database_config["database"],
        )
        try:
            yield connection
            connection.commit()
        finally:
            connection.close()
