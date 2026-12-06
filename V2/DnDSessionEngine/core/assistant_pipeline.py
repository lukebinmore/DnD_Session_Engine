from DnDSessionEngine.core.theme import con
from DnDSessionEngine.core.local_llm import (
    launch_llm_server,
    launch_embedding_server,
    shutdown_llm_server,
    run_local_generation,
    generate_embedding,
)
from DnDSessionEngine.core.database import (
    get_records,
    save_search_documents,
    clear_table,
    search_similar_documents,
    get_record_field,
)
from DnDSessionEngine.core.data_manager import kanka_to_db, build_manifest
from html import unescape
from rich.markdown import Markdown
import re
import logging

logger = logging.getLogger(__name__)

CHUNK_SIZE = 1000
CHUNK_OVERLAP = 150

SYSTEM_PROMPT = """You are an intelligent Dungeons & Dragons assistant.

You can help with:
- Questions about the user's established campaign.
- D&D rules, mechanics and worldbuilding.
- Creative tasks such as generating names, characters, locations and ideas.
- General questions and other unrelated requests.

When campaign information is provided:
- Treat it as the authoritative source for established campaign facts.
- Never invent campaign facts or present assumptions as established facts.
- Clearly distinguish established facts from creative suggestions.
- Use the manifest to identify entities referenced by ID.
- Replace [entity:ID] references in campaign information with their corresponding names where possible.
- The manifest describes entity identities and relationships; it does not establish campaign events or actions.
- Only use retrieved campaign information as evidence for what happened.
- Never invent details to fill gaps in the retrieved information.

When campaign information is not provided:
- Answer using your general knowledge and creative abilities.
- Do not assume the question relates to established campaign events.

If you do not have enough information to answer accurately, say so.
"""


def answer_campaign_question(question, manifest):
    retrieved_fields = retrieve_campaign_context(question)
    context = format_campaign_context(retrieved_fields)

    prompt = f"""
MANIFEST
{manifest}

CAMPAIGN INFORMATION:
{context if context else "No campaign information was retrieved for this question."}

USER QUESTION:
{question}
"""

    return run_local_generation(
        prompt,
        system_prompt=SYSTEM_PROMPT,
        temperature=0.6,
        json_output=False,
    )


def format_campaign_context(retrieved_fields):
    context = []

    for result in retrieved_fields.values():
        text = unescape(re.sub(r"<[^>]+>", " ", result["content"])).strip()

        context.append(f"Source: {result['source']}\n" f"Name: {result['name']}\n" f"Content:\n{text}")

    return "\n\n".join(context)


def retrieve_campaign_context(question, limit=6):
    query_embedding = generate_embedding(question)
    results = search_similar_documents(query_embedding, limit)

    retrieved_fields = {}

    for result in results:
        record_id = result["record_id"]
        field = result["field"]

        key = (record_id, field)

        if key in retrieved_fields:
            continue

        content = get_record_field(record_id, field)

        if not content:
            continue

        # Retrieve the entity's name
        source = get_record_field(record_id, "name")

        # Determine the appropriate content name
        if field.startswith("posts["):
            post_index = int(field.split("[")[1].split("]")[0])
            name = get_record_field(record_id, f"posts[{post_index}].name")
            name = f"Post - {name}" if name else "Post"
        else:
            name = "Summary"

        retrieved_fields[key] = {"source": source or "Unknown", "name": name, "content": content}

    return retrieved_fields


def index_campaign():
    clear_table("search_index")
    records = get_records()

    for record_id, record in records.items():
        documents = generate_entity_embeddings(record_id, record)
        save_search_documents(documents)


def generate_entity_embeddings(record_id, record):
    documents = extract_entity_documents(record_id, record)

    for document in documents:
        document["embedding"] = generate_embedding(document["text"], title=document["entity_name"])
        del document["text"]

    return documents


def chunk_text(text):
    chunks = []
    start = 0

    while start < len(text):
        end = min(start + CHUNK_SIZE, len(text))

        if end < len(text):
            split = text.rfind(" ", start + CHUNK_OVERLAP, end)

            if split != -1:
                end = split

        chunks.append(text[start:end].strip())

        if end >= len(text):
            break

        start = end - CHUNK_OVERLAP

    return [chunk for chunk in chunks if chunk]


def extract_entity_documents(record_id, record):
    documents = []
    searchable_fields = {
        "entry",
        "posts",
    }

    def extract(value, field):
        if isinstance(value, dict):
            for key, item in value.items():
                if key in searchable_fields:
                    extract(item, f"{field}.{key}" if field else key)

        elif isinstance(value, list):
            for index, item in enumerate(value):
                extract(item, f"{field}[{index}]")

        elif isinstance(value, str) and value.strip():
            text = unescape(re.sub(r"<[^>]+>", " ", value)).strip()

            if text:
                for index, chunk in enumerate(chunk_text(text)):
                    documents.append(
                        {
                            "record_id": record_id,
                            "entity_id": record.get("entity_id"),
                            "entity_name": record.get("name", "Unknown"),
                            "entity_type": record.get("entity_type", "Unknown"),
                            "field": field,
                            "chunk_index": index,
                            "text": chunk,
                        }
                    )

    for field, value in record.items():
        if field in searchable_fields:
            extract(value, field)

    return documents


def run_assistant_pipeline():
    con.rule("AI Campaign Assistant Setup", style="rule.header")

    try:
        con.rule("LLM Server Setup", style="rule.section")
        launch_embedding_server()
        launch_llm_server()
        logger.info("Updating local database from Kanka...")
        kanka_to_db()
        logger.info("Local database updated from Kanka successfully!")

        logger.info("Preparing embeddings for local ai model...")
        index_campaign()
        logger.info("Embeddings for local ai model prepared successfully!")

        logger.info("Building entity manifest for local ai model...")
        manifest = build_manifest()
        logger.info("Entity manifest for local ai model built successfully!")

        con.clear()
        con.rule("AI Campaign Assistant", style="rule.header")

        while True:
            con.rule("New Query", style="rule.section")
            con.print("What is your question?: (Blank to exit) ", end="", style="menu.key")
            user_query = input()

            if not user_query:
                break

            con.rule("AI Response", style="rule.dim")
            con.print(Markdown(answer_campaign_question(user_query, manifest)))

    finally:
        shutdown_llm_server()
