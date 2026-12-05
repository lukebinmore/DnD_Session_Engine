from DnDSessionEngine.core.theme import con
from surrealdb import Surreal, RecordID
import logging
import re

logger = logging.getLogger(__name__)

db = None


def search_similar_documents(embedding, limit=5):
    query = f"""
        SELECT
            *,
            vector::distance::knn() AS distance
        FROM search_index
        WHERE embedding <|{limit}, 40|> $embedding
        ORDER BY distance ASC;
    """

    return db.query(query, {"embedding": embedding}).first()


def save_search_documents(documents):
    results = []
    for document in documents:
        result = db.create("search_index", document)
        results.append(result)
    return results


def clear_table(table):
    db.query(f"DELETE {table};").execute()


def find_ref(key, ids, entity_type=None, array=False, single=True):
    query = f"""
        SELECT VALUE id FROM entities
        WHERE type::field($key) {'CONTAINS' if array else '='} $eid
        {'AND entity_type = $entity_type' if entity_type else ''}
        {'LIMIT 1' if single else ''}
    """
    query_data = {"key": key, "eid": ids}
    query_data.update({"entity_type": entity_type}) if entity_type else None
    if single:
        results = db.query(query, query_data).first()
    else:
        results = db.query(query, query_data).execute()

    return results[0] if results else None


def find_id(key, value, entity_type=None):
    query = f"""
        SELECT VALUE id FROM entities
        WHERE type::field($key) = $value
        {'AND entity_type = $entity_type' if entity_type else ''}
        LIMIT 1
    """
    query_data = {"key": key, "value": value}
    query_data.update({"entity_type": entity_type}) if entity_type else None
    results = db.query(query, query_data).first()

    return results[0] if results else None


def get_record_field(id, field):
    if not isinstance(id, RecordID):
        id = RecordID("entities", id)
    record = db.select(id).execute()
    value = record

    for part in re.split(r"\.|\[|\]", field):
        if not part:
            continue
        if isinstance(value, list):
            value = value[int(part)]
        elif isinstance(value, dict):
            value = value.get(part)
        else:
            return None

        if value is None:
            return None
    return value


def get_records(ids=None, entity_type=None):
    results = {}
    if ids:
        if not isinstance(ids, list):
            ids = [ids]

        for id in ids:
            if not isinstance(id, RecordID):
                id = RecordID("entities", id)

            result = db.select(id).execute()
            result = format_record(result)
            results.update(result)
    else:
        raw_results = db.select("entities").execute()
        for result in raw_results:
            result = format_record(result)
            results.update(result)

    if entity_type:
        for id in list(results):
            if results[id].get("entity_type") != entity_type:
                del results[id]

    return results


def save_records(data, overwrite=False):
    results = {}
    if isinstance(data, list):
        for record in data:
            id = record.pop("id", None)
            result = save_record(record, id, overwrite)
            results.update(result)
    elif isinstance(data, dict):
        for id, record in data.items():
            result = save_record(record, id, overwrite)
            results.update(result)
    return results


def save_record(data, id=None, overwrite=False):
    if id:
        if not overwrite:
            result = db.update(id).merge(data)
        else:
            result = db.update(id).replace(data)
    else:
        result = db.create("entities", data)
    result = format_record(result)
    return result


def format_record(record):
    record_id = record.pop("id")
    return {record_id: record}


def create_tables():
    db.query("""
        DEFINE TABLE IF NOT EXISTS entities SCHEMALESS;
        DEFINE TABLE IF NOT EXISTS search_index SCHEMALESS;
    """).execute()

    db.query("""
        DEFINE FIELD IF NOT EXISTS entity_type ON TABLE entities TYPE string;
        DEFINE FIELD IF NOT EXISTS locations ON TABLE entities TYPE option<array<record>> REFERENCE;
        DEFINE FIELD IF NOT EXISTS parent_id on TABLE entities TYPE option<record> REFERENCE;
        DEFINE FIELD IF NOT EXISTS creators ON TABLE entities TYPE option<array<record>> REFERENCE;
        DEFINE FIELD IF NOT EXISTS entity_id_ref ON TABLE entities TYPE option<record> REFERENCE;
        DEFINE FIELD IF NOT EXISTS character_id ON TABLE entities TYPE option<record> REFERENCE;
        DEFINE FIELD IF NOT EXISTS organisation_id ON TABLE entities TYPE option<record> REFERENCE;
    """).execute()

    db.query("""
        DEFINE FIELD IF NOT EXISTS embedding ON TABLE search_index TYPE array<float>;
        DEFINE INDEX IF NOT EXISTS embedding_idx ON search_index
        FIELDS embedding
        HNSW DIMENSION 768
        DIST COSINE;
    """).execute()


def close_database():
    global db
    logger.info("Closing connection to local database...")
    if db is not None:
        db.close()
        db = None
    logger.info("Connection to local database closed successfully!")


def initialise_database():
    global db, connection

    logger.info("Initialising database...")
    try:
        db = Surreal("mem://")
        db.connect()
        db.use("dnd_session_engine", "campign")
        create_tables()
        logger.info("Initialising database, Done!")
    except Exception:
        logger.error("Failed to initilialise database!")
        raise
