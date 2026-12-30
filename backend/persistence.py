import pickle
import sqlite3
from datetime import datetime, timezone
from pathlib import Path


WORLD_SAVE_SCHEMA = 2


class WorldPersistence:
    def __init__(self, database="civilization.db") -> None:
        self.database = Path(database)

    def connect(self):
        connection = sqlite3.connect(self.database)
        connection.execute(
            "create table if not exists save("
            "id integer primary key,"
            "data blob"
            ")"
        )
        connection.execute(
            "create table if not exists save_metadata("
            "id integer primary key,"
            "schema_version integer not null,"
            "seed integer not null,"
            "tick integer not null,"
            "population integer not null,"
            "created_at text not null"
            ")"
        )
        return connection

    def save_world(self, world):
        envelope = {
            "schema": WORLD_SAVE_SCHEMA,
            "world": world,
        }
        payload = pickle.dumps(envelope)
        created_at = datetime.now(timezone.utc).isoformat()
        with self.connect() as connection:
            connection.execute(
                "replace into save values(1,?)",
                (payload,),
            )
            connection.execute(
                "replace into save_metadata "
                "(id,schema_version,seed,tick,population,created_at) "
                "values(1,?,?,?,?,?)",
                (
                    WORLD_SAVE_SCHEMA,
                    int(world.seed),
                    int(world.tick),
                    len(world.humans),
                    created_at,
                ),
            )

    def load_world(self):
        with self.connect() as connection:
            row = connection.execute(
                "select data from save where id=1"
            ).fetchone()
            metadata = connection.execute(
                "select schema_version,seed,tick,population,created_at "
                "from save_metadata where id=1"
            ).fetchone()
        if not row:
            return None, None

        value = pickle.loads(row[0])
        if isinstance(value, dict) and "schema" in value:
            schema = int(value["schema"])
            if schema != WORLD_SAVE_SCHEMA:
                raise ValueError(f"Unsupported world save schema: {schema}")
            world = value.get("world")
        else:
            world = value
        return world, metadata
