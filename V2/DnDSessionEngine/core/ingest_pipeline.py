from DnDSessionEngine.core.theme import con
from DnDSessionEngine.core.config import TRUTH_LOG_DIR
from DnDSessionEngine.core.helpers import prompt_for_file, build_table, read_json_file, dump_to_file
from DnDSessionEngine.core.data_manager import kanka_to_db, build_manifest, record_ids_to_strings, gemini_to_kanka
from DnDSessionEngine.core.gemini import upload_file_to_gemini, run_gemini_generation
from DnDSessionEngine.core.kanka_config import KANKA_ENTITY_MODULES, KANKA_ENTITY_TEMPLATES
from DnDSessionEngine.core.kanka import kanka_post
from DnDSessionEngine.core.database import get_records, get_record_field, find_id
from rich.prompt import Confirm, IntPrompt, Prompt
from datetime import datetime
import traceback
import logging
import json

from rich.pretty import pprint

logger = logging.getLogger(__name__)

TRUTH_LOG_SYSTEM_PROMPT = """You are an objective, meticulous scribe for a Dungeons & Dragons campaign.
Listen to the session audio and produce a high-recall, chronological Truth Log. Preserve every meaningful in-game event and concrete detail that can be reliably heard. This log will be used by later steps to update session notes and campaign entities, so do not compress away facts those steps may need.

SCOPE AND ACCURACY
- Include in-game events, decisions, dialogue substance, discoveries, consequences, and relevant game outcomes.
- Exclude unrelated out-of-character chatter, food, interruptions, and table logistics.
- If an out-of-character clarification corrects or establishes what happened in the game, record the corrected in-game fact.
- Never invent, infer hidden thoughts, or embellish. Distinguish what a character says from what is confirmed to be true.
- If a name, speaker, quantity, or outcome is unclear, say it is unclear rather than guessing.
- Use the exact spelling of known campaign entities when the match is clear. Otherwise, record the name as heard and do not force a match.

CHRONOLOGY AND DETAIL
- Order events strictly chronologically, prefixing each entry with an audible timestamp using [HH:MM] or [MM:SS].
- Separate distinct meaningful beats into individual entries in the array. Keep connected actions together only when splitting them would lose their cause-and-effect relationship.
- Do not summarize a sequence as "the party explored," "they fought," or "they discussed it" when the audio contains specific actions or outcomes.
- For each beat, include who acted, what they did or said, who or what was affected, and the result or consequence whenever those details are audible.
- Preserve meaningful reactions, failed attempts, costs, risks, disagreements, changes of plan, and follow-up actions.
- Avoid filler and exact verbatim dialogue unless the wording itself is important, such as a name, promise, bargain, threat, password, oath, or revealing statement.

PLAYER CHARACTERS AND THE PARTY
- Track player-character actions individually when the character can be identified. Do not guess which character acted based only on the real-world player's voice.
- Use "the party" for collective actions, shared decisions, group reactions, or actions whose individual actor is unclear.
- Make shared party events and decisions explicit so they can be recorded in the campaign's group entity.
- Preserve important interactions between characters, NPCs, and the party, including agreements, conflicts, assistance, trust, suspicion, and changes in relationships.
- Record observable character behavior and explicit statements relevant to goals, ideals, flaws, or changes in outlook. Do not diagnose personality or infer motivation.
- Use character names consistently. Avoid ambiguous pronouns when naming the character would make the event clearer.

CAPTURE WHEN PRESENT
- Names and descriptions of people, places, groups, shops, deities, objects, clues, and destinations.
- Exploration, routes taken, locations entered or left, discoveries, environmental details, and meaningful sensory descriptions.
- Conversations: who spoke, the substance of important statements, questions, answers, negotiations, promises, threats, secrets, and reactions.
- Combat: meaningful movement, attacks, spells, abilities, assistance, targets, hits or misses, damage, healing, conditions, resource use, changes in advantage, and the final outcome. Include dice or rule details only when they explain a meaningful result.
- Exact quantities of currency, items, supplies, rewards, purchases, losses, and transfers; identify who gave, received, found, or used them.
- Changes to status, injuries, curses, affiliations, leadership, ownership, relationships, goals, plans, and unresolved threats.
- Important NPC voice traits when clearly performed or described. For an NPC's first deliberate introduction, record the initial distinctive voice as canonical; do not replace it with a later lapse in accent or performance.

OUTPUT FORMAT
- Return ONLY a valid JSON array of strings.
- Each array element must represent one chronological event and include its timestamp.
- Do not wrap the array in markdown backticks. Do not add introductory text, explanations, analysis, or conclusions outside the array.
- Ensure the JSON is valid, with correctly escaped quotation marks and special characters.
- Be concise at the sentence level, but do not omit meaningful details for the sake of keeping the log short.
"""

ENTITY_LIST_SYSTEM_PROMPT = """You are an expert tabletop RPG campaign archivist and entity resolution engine.
Your task is to analyze a chronological session Truth Log against an existing Campaign Manifest to identify:
1. "new": Brand-new entities that must be created in the campaign tracker.
2. "updates": Existing entities that experienced meaningful narrative developments during the session.

You are identifying entities only. Do not extract detailed updates, write summaries, or generate new entity information beyond what is required to identify them.

### INPUT DATA DEFINITIONS:
- Manifest: A record of known entities containing ID, Name and other relevent details.
- Truth Log: Chronological bullet points of events, dialogue, discoveries, and actions from the session.

### RESOLUTION RULES:
1. CROSS-REFERENCE SUMMARIES & ALIASES FIRST:
   - Before declaring an entity "new", check existing manifest names, aliases, and other fields.
   - If an unnamed character or entity appears in the Truth Log (e.g., "a dwarf with a scarred left eye", "the hooded informant"), compare their distinctive physical traits, gear, or affiliations against the manifest.
   - If a strong, unique match exists, treat it as an existing entity under "updates", NOT a new one. Do not merge on generic traits alone (e.g., being a "human guard" is not enough).
   - Do not assume two entities are the same simply because they share a name. Consider their type and context.

2. "new" ENTITIES:
   - Must be entities appearing in the campaign for the first time with no prior match in the manifest.
   - If a notable entity lacks a formal name, assign a concise, distinct title (e.g., "Scarred Silver Knight", "The Whispering Skull").
   - Names must be concise proper nouns without parenthetical notes or narrative fluff (e.g., write "Enchanted Bone Dagger", NEVER "The bone dagger found under the floorboards").
   - Deduplicate locations: do not create sub-entries for generic streets, alleyways, or doorways if the overarching settlement or establishment is present. Only include these if a location or entity seems notable.
   - Ignore mundane background props, common items, and nameless background mobs.

3. "updates" ENTITIES (PROGRESSION & RENAMES):
   - Must be an existing entity from the manifest that experienced significant plot development, combat, dialogue, movement, injury, or discovery or general information updates.
   - Passive background mentions do not warrant an update.
   - Reference existing entities STRICTLY by their string `ID` from the manifest (NOT Entity_ID). Never invent IDs.
   - IDENTITY REVEALS / RENAMES: If an existing entity previously tracked under a placeholder or descriptor (e.g., "Shadowy Figure") has their true name revealed (e.g., "Master Vidal"), add their ID to the updates list.

### OUTPUT FORMAT:
Return ONLY a valid JSON object matching the schema below. Do not wrap in markdown code fences (no ```json), and do not include reasoning, explanations, or conversational filler.

{
  "new": [
    {
      "name": "Exact Canonical Name or Concise Descriptor",
      "type": "#KEYS#",
    }
  ],
  "updates": [12301240, Another ID]
}""".replace("#KEYS#", " | ".join([key for key in KANKA_ENTITY_MODULES]))

UPDATES_SYSTEM_PROMPT = """You are an expert tabletop RPG campaign archivist and entity updater.
Your task is to analyze a session Truth Log and update target entities according to strict module templates.

### INPUT DATA DEFINITIONS:
1. Entities to update: A collection of existing entity records to evaluate.
2. Templates: Schema definitions specifying field types, required flags ("required: yes/no"), and action rules for each entity module.
3. Manifest: A lookup directory (name, id, type and other data) used to resolve entity names to their integer IDs for relational fields and entity tagging.
4. Truth Log: Chronological bullet points of events, actions, and discoveries from the current session.

### TARGET EVALUATION & PLAYER CHARACTERS:
- TREAT ALL ENTITIES EQUALLY: Entities with type "Player" (player characters) MUST be updated with the exact same rigor as NPCs and locations. When players experience events, change statuses, enter locations, reveal traits, or acquire titles/items in the Truth Log, update their respective fields immediately.

### FIELD ACTION SEMANTICS:
Only apply changes to fields explicitly defined in the corresponding module template:
- "required: yes": If a field is flagged as required in the template and is currently missing, null, or empty, you MUST populate it using details from the Truth Log or logical inference based on the session's context.
- "default": Fill any blanks, or update the field if the Truth Log provides new, clarifying, or expanded canonical information. Otherwise, omit.
- "fill if empty": Supply a value ONLY if the field is currently missing, null, or empty, and the Truth Log provides the information.
- "append": Preserve all existing elements in the array and append any new, distinct items identified in the Truth Log (e.g. integer IDs mapped from the Manifest). Never duplicate existing values.

### DELTA RULES:
1. OUTPUT MINIMAL DELTAS ONLY: For each updated entity, include `id` and ONLY the specific fields being modified, populated, or appended.
2. EXCLUDE UNCHANGED FIELDS: Do not echo unchanged fields or static attributes. If an existing field did not change, omit it from that entity's object.
3. EXCLUDE UNMODIFIED ENTITIES: If an entity was evaluated but required zero field additions or changes, omit that entity entirely from the output dictionary.
4. TUPLE PAIRS: Fields marked as "array of string pairs" must be output as arrays of 2-item arrays: [["Key", "Value"], ...].
5. RELATIONAL IDS: Relational fields (e.g., location_id, locations, families) must contain strictly string `id` values mapped via the Manifest unless explicitly stated in the template description.

### SPECIAL RULES:
1. Whenever mentioning any known entity in any text/entry field, you must link it using the exact syntax `[entity:entity_id]` (e.g., `[entity:12345]'s` or `[entity:12345]`), resolving `entity_id` against the Manifest. Do not include a custom display name in the tag.

### OUTPUT FORMAT:
Return ONLY a valid JSON array of sparse delta objects. Do not wrap in markdown code fences (no ```json), and include no conversational text or preamble.

[
  {
    "id": 1u01hj087s58,
    "status_id": 3
  },
  {
    "id": s13f8u451j02,
    "location_id": d5841k0hga2,
    "title": "Former Guard Captain"
  }
]
"""

POSTS_SYSTEM_PROMPT = """You are a campaign archivist tracking updates for tabletop roleplaying entities in Kanka.
Your task is to analyze the provided session truth log and generate log posts for eligible entities that experienced notable events, actions, changes, or revelations during the current session.

### Input Data Available:
1. **Truth Log**: The factual record of what transpired during the current session.
2. **Manifest**: Master reference list of campaign entities (containing IDs, entity_id's, canonical names, types, and descriptions).
3. **Existing Posts**: Previously logged posts for candidate entities (structured by id: list of prior post titles/entries).
4. **Target entity_ids**: The explicit list of candidate entity_ids to evaluate for post creation.

### Strict Generation & Filtering Rules:
1. **Target Boundary**: You may ONLY evaluate and generate posts for IDs (NOT Entity_ID's) explicitly provided in the candidate list. Never invent or include an id not present in that list.
2. **Cardinality Limit**: Output at most ONE post per candidate entity. If an entity experienced multiple events, consolidate them into a single coherent entry, using <p></p> tags to seperate paragraphs.
3. **No Duplicate or Redundant Posts**:
   - Inspect the entity's prior entries in `Existing Posts`.
   - Do NOT create a post if the events from this session are already described or recorded in existing posts for that entity.
4. **Significance Threshold (Worthwhile Check)**:
   - Generate a post ONLY if the entity was directly involved in meaningful, noteworthy, or state-changing events during this session (e.g., plot revelations, combat encounters, dialogues of consequence, status/location changes, or acquired knowledge).
   - Skip entities that only had passive, trivial, background, or passing mentions (e.g., walking past an NPC, generic merchant transactions, or ambient environment mentions).
   - If an entity had no meaningful action or development, generate nothing for it.
5. **Prose & Style**:
   - `name`: A concise, informative title capturing the core event or encounter (e.g., "Ambush at the Crossroads", "Interrogation by the Guard Captain", "Discovery of the Ruined Archive"). Do not prefix with dates or session numbers unless necessary.
   - `entry`: Write in past-tense, matter-of-fact narrative prose summarizing the entity's experiences, actions, and observations during the session. Keep it structured in plain text or simple paragraph HTML tags (`<p>...</p>`). Do NOT attempt to format entity links or brackets here—output plain canonical names.

### SPECIAL RULES:
1. Whenever mentioning any known entity in any text/entry field, you must link it using the exact syntax `[entity:entity_id]` (e.g., `[entity:12345]'s` or `[entity:12345]`), resolving `entity_id` against the Manifest. Do not include a custom display name in the tag.

### Output Format:
Return ONLY a valid JSON array of objects conforming exactly to this structure:
```json
[
  {
    "id": 1g2f34aa5ys6,
    "name": "Brief Descriptive Title",
    "entry": "<p>A concise, objective record of the events and experiences this entity had during the session.</p>"
  }
]
"""

JOURNAL_SYSTEM_PROMPT = """You are a campaign chronicler and tabletop co-DM assistant.
Your task is to analyze the provided campaign manifest, current session truth log, and previous session truth log to generate a structured journal entry consisting of a thematic title and a cohesive narrative recap.

### Guidelines:
1. Ground all narrative events strictly in the current session truth log, using the previous session truth log only for context or resolving continuing plot threads.
2. Cross-reference the campaign manifest to ensure exact canonical names, titles, affiliations, and locations are maintained throughout.
3. Write the summary in past-tense narrative prose spanning 2 to 3 cohesive paragraphs. Focus on party actions, major discoveries, combat encounters, social developments, and quest milestones.
4. Each paragraph in the summary must be wrapped in <p></p> tags.
5. Do NOT mention out-of-character mechanics, dice rolls, checks, saving throws, damage numbers, logs, manifests, or game metadata.
6. Generate a punchy, evocative, episode-style title (2 to 6 words) reflecting the session's central revelation, conflict, or turning point. Avoid generic titles like "The Adventure Continues" or "Session Recap".
7. Return ONLY a valid JSON object matching the exact schema below, with no markdown code fences (no ```json), introductory filler, or commentary.

### SPECIAL RULES:
1. Whenever mentioning any known entity in any text/entry field, you must link it using the exact syntax `[entity:entity_id|display_text]` (e.g., `[entity:12345|Greg's]` or `[entity:12345|the Captain]`), resolving `entity_id` against the Manifest and using whatever natural word, possessive, or phrasing you would have otherwise written for `display_text`.

### JSON Schema:
{
  "name": "Short Thematic Title Here",
  "summary": "<p>First paragraph detailing opening movements and rising action...</p><p>Second paragraph detailing major conflicts, investigations, or discoveries...</p><p>Final paragraph detailing session resolution, lingering cliffhangers, or immediate aftermath...</p>"
}
"""


def upload_journal(payloads, curr_journal):
    mode = "PUT" if curr_journal else "POST"
    logger.info(f"Uploading journal to Kanka via {mode}...")
    journal_payload = payloads.get("journal")
    post_payload = payloads.get("post")

    if curr_journal:
        journal_id = get_record_field(curr_journal, "kanka_id")
        journal_entity_id = get_record_field(curr_journal, "entity_id")
        post_id = get_record_field(curr_journal, "posts")
        if post_id:
            post_id = post_id[0].get("post_id")

        kanka_post(f"journals/{journal_id}", journal_payload, mode="PUT")
        kanka_post(f"entities/{journal_entity_id}/posts/{post_id}", post_payload, mode="PUT")
    else:
        journal = kanka_post("journals", journal_payload)
        post_payload["entity_id"] = journal["entity_id"]

        kanka_post(f"entities/{journal["entity_id"]}/posts", post_payload)

    logger.info(f"Journal uploaded to Kanka via {mode} Successfully!")


def generate_journal(session_data, curr_truth, prev_truth, manifest):
    logger.info("Generating journal payload for Kanka...")

    logger.info("Building journal payload prompt for Gemini...")
    curr_truth_text = "\n".join(curr_truth if curr_truth else [])
    prev_truth_text = "\n".join(prev_truth if prev_truth else [])
    prompt = f"Summary Context:\n{manifest}\n\nTruth Log:\n{curr_truth_text}\n\nPrevious Truth Log:\n{prev_truth_text}"
    logger.info("Journal prompt for Gemini built successfully!")

    logger.info("Generating session summary and name using gemini...")
    response = run_gemini_generation(prompt, JOURNAL_SYSTEM_PROMPT)
    summary = response.get("summary", None)
    post_name = response.get("name", None)
    logger.info("Built session summary and name using gemini successfully!")

    logger.info("Building Kanka entity payloads for session and post...")
    journal_payload = {
        "name": f"Session {session_data["Session Number"]}",
        "entry": summary,
        "type": "Session Log",
        "date": session_data["Session Date"],
    }
    post_payload = {
        "name": post_name,
        "entry": "".join([f"<p>{a}</p>" for a in curr_truth]),
        "entity_id": "",
    }
    logger.info("Kanka payloads built successfully!")

    logger.info("Journal generated for Kanka successfully!")
    return {"journal": journal_payload, "post": post_payload}


def get_existing_journal(session_data):
    session_name = f"Session {session_data["Session Number"]}"
    logger.info(f"Searching for {session_name} journal entry...")

    journal = find_id("name", session_name, entity_type="journals")
    print(journal)
    if journal:
        logger.info(f"{session_name} journal entry found!")
        return journal
    logger.info(f"{session_name} journal entry not found!")
    return None


def post_posts(posts, session_data):
    logger.info(f"Uploading {len(posts)} posts to Kanka...")
    for post in posts:
        id = post.pop("id")
        con.print(f" - Posting Post For: {get_record_field(id, "name")}", style="highlight")
        eid = get_record_field(id, "entity_id")
        session_name = f"Session {session_data["Session Number"]}:"
        post["settings"] = {"collapsed": 1}
        post["position"] = 1
        if session_name not in post["name"]:
            post["name"] = f"{session_name} {post["name"]}"
        kanka_post(f"entities/{eid}/posts", post)
        con.print(f" - Sorting Posts For: {get_record_field(id, "name")}", style="highlight")
        prev_posts = get_record_field(id, "posts") or []
        prev_posts.sort(key=sort_posts)
        for p in range(len(prev_posts)):
            kanka_post(f"entities/{eid}/posts/{prev_posts[p].get("post_id")}", {"position": p + 2}, mode="PATCH")
    logger.info(f"Posts uploaded {len(posts)} to Kanka successfully!")


def sort_posts(post):
    name = post.get("name")

    try:
        session_number = int(name.split(":")[0].split(" ")[1])
        return (0, -session_number, "")
    except (ValueError, IndexError):
        created = datetime.strptime(post.get("created"), "%Y-%m-%dT%H:%M:%S.%fZ")
        return (1, 0, -created.timestamp())


def generate_posts(entities, truth_log, manifest):
    logger.info("Generating entity posts using Gemini...")
    truth_log = "\n".join(truth_log)
    existing_posts = json.dumps(build_posts_map(entities), indent=2)
    prompt = f"Entities to generate posts for:\n{entities}, Existing entity posts:\n{existing_posts}\n\nManifest:\n{manifest}\n\nTruth Log:\n{truth_log}"
    response = run_gemini_generation(prompt, POSTS_SYSTEM_PROMPT)
    logger.info("Entity posts generated using Gemini successfully!")
    return response


def build_posts_map(entities):
    logger.info("Loading full entity posts list from campaign map...")
    posts = {}
    for entity in entities:
        entity_posts = get_record_field(entity, "posts")
        if entity_posts:
            posts[entity] = entity_posts

    return posts


def post_updates(entities):
    logger.info(f"Uploading {len(entities)} updates to Kanka...")
    for value in entities:
        kanka_post(value.get("url"), value.get("payload"), mode=value.get("mode"))
    logger.info(f"{len(entities)} updates uploaded to Kanka successfully!")


def generate_updates(entities, truth_log, manifest):
    logger.info("Generating entity updates using Gemini...")
    truth_log = "\n".join(truth_log)
    entities = record_ids_to_strings(get_records(entities))
    entities = json.dumps(entities, indent=2)
    templates_str = json.dumps(KANKA_ENTITY_TEMPLATES, indent=2)
    prompt = f"Entities to update:\n{entities}\n\nTemplates:\n{templates_str}\n\nManifest:\n{manifest}\n\nTruth Log:\n{truth_log}"
    response = run_gemini_generation(prompt, UPDATES_SYSTEM_PROMPT)
    logger.info("Entity updates generated using Gemini successfully!")
    return response


def build_entities_list(data):
    logger.info("Building entity list...")
    entities = []
    new = data.get("new")
    updates = data.get("updates")

    if new:
        entities.extend(new)

    if updates:
        entities.extend(updates)
    logger.info("Entity list built successfully!")

    return entities


def post_new_entities(data):
    entity_ids = []
    logger.info("Posting new entities to Kanka...")
    for entity in data.get("new", []):
        name = entity.get("name")
        module = entity.get("type")
        if not name or not module:
            continue

        con.print(f" - Posting: {module.title()} - {name.title()}", style="highlight")
        payload = {"name": name}
        response = kanka_post(module, payload)
        response["entity_type"] = module
        response = kanka_to_db([response])
        entity_ids = [id.id for id in response]
    logger.info("Posted new entities to Kanka successfully!")
    return entity_ids


def get_session_entities(manifest, truth_log):
    logger.info("Identifying new and existing entity updates...")
    truth_text = "\n".join(truth_log)
    prompt = f"Manifest:\n{manifest}\n\nTruth Log:\n{truth_text}"
    response = run_gemini_generation(prompt, ENTITY_LIST_SYSTEM_PROMPT)
    new_entities = response.get("new", [])
    update_entities = response.get("updates", [])
    logger.info(f"Result: {len(new_entities)} New Entities, {len(update_entities)} Existing Entities")
    logger.info("New and existing entity updates identified successfully!")
    return response


def generate_truth_log(session_file, session_data, manifest, prev_truth_log):
    logger.info(f"Generating truth log for Session {session_data["Session Number"]}...")
    truth_log_file_name = f"Session {session_data["Session Number"]}.json"
    truth_log_path = TRUTH_LOG_DIR / truth_log_file_name
    uploaded_file = upload_file_to_gemini(session_file)

    prompt_text = build_truth_log_prompt(session_data, manifest, prev_truth_log)

    curr_truth_log = run_gemini_generation(prompt_text, TRUTH_LOG_SYSTEM_PROMPT, uploaded_file)
    dump_to_file(curr_truth_log, truth_log_path, truth_log_file_name)
    logger.info(f"Session {session_data["Session Number"]} truth log built successfully!")
    return curr_truth_log


def build_truth_log_prompt(session_data, manifest, prev_truth_log):
    logger.info("Building session prompt for Gemini...")
    context_text = f"Session Context:\n"
    context_text += f"- Session Number: {session_data.get('Session Number')}\n"
    context_text += f"- Session Date: {session_data.get('Session Date')}\n\n"
    context_text += f"Campaign Manifest (Known Entities):\n{manifest}\n"
    context_text += "Previous Session Truth Log:\n"
    context_text += "\n".join(prev_truth_log) if prev_truth_log else "None (First session)\n\n"
    context_text += "Task:\nListen to the attached audio session and generate the chronological Truth Log adhering strictly to the system instructions."
    logger.info("Session prompt built successfully!")
    return context_text


def get_truth_log(session_data, title, current=False):
    logger.info(f"Retrieving {title.lower()}...")
    session_num = session_data.get("Session Number")
    if not current:
        session_num += -1
    file_name = f"Session {session_num}.json"
    file_path = TRUTH_LOG_DIR / file_name
    truth_log = read_json_file(file_path, title)
    return truth_log


def get_session_data():
    logger.info("Collecting current session data...")
    session_data = {}
    while True:
        con.print("Please provide the following information for this session:")
        try:
            session_num = IntPrompt.ask("[menu.key] - Session Number[/]", console=con)
            if session_num < 0:
                raise Exception()
            session_date = Prompt.ask("[menu.key] - Session Date (E.G 05/11/2026)[/]", console=con)
            session_date = datetime.strptime(session_date, "%d/%m/%y").date()

            session_data = {"Session Number": session_num, "Session Date": session_date}

            build_table(session_data, ["Key", "Value"], "Current Session Settings")
            if Confirm.ask("[menu.key]Is this information correct?[/]", console=con, default=True):
                break

        except Exception as e:
            con.print("Invalid data entered. Please try again", style="warning")
            input("Press enter to continue ")

    logger.info("Current session data collected successfully!")
    return session_data


def run_ingest_pipeline():
    con.rule("Session Ingest", style="rule.header")

    try:
        con.rule("Data Retriveal", style="rule.section")
        logger.info("Updating local database from Kanka...")
        kanka_to_db()
        logger.info("Local database updated from Kanka successfully!")
        manifest = build_manifest()
        session_data = get_session_data()
        prev_truth_log = get_truth_log(session_data, "Previous session truth log")
        curr_truth_log = get_truth_log(session_data, "Existing session truth log", True)

        use_existing = False
        if curr_truth_log:
            use_existing = Confirm.ask(
                "[menu.key]Would you like to use the existing truth log?[/]", console=con, default=True
            )

        if not use_existing:
            session_file = prompt_for_file()

            con.rule("Truth Log Generation", style="rule.section")
            curr_truth_log = generate_truth_log(session_file, session_data, manifest, prev_truth_log)

        con.rule("Entity Identification", style="rule.section")
        results = get_session_entities(manifest, curr_truth_log)
        if results.get("new"):
            results["new"] = post_new_entities(results)
        entities_to_update = build_entities_list(results)
        manifest = build_manifest()

        con.rule("Entity Update Generation", style="rule.section")
        updates_raw = generate_updates(entities_to_update, curr_truth_log, manifest)
        if updates_raw:
            updates = gemini_to_kanka(updates_raw)
            post_updates(updates)
            kanka_to_db()
            manifest = build_manifest()
        else:
            logger.info("No updates to process!")

        con.rule("Post Generation", style="rule.section")
        posts = generate_posts(entities_to_update, curr_truth_log, manifest)
        if posts:
            post_posts(posts, session_data)
        else:
            logger.info("No posts to process!")

        con.rule("Journal Generation", style="rule.section")
        curr_journal = get_existing_journal(session_data)

        use_existing = False
        if curr_journal:
            use_existing = Confirm.ask(
                "[menu.key]Would you like to use the existing journal entry?[/]", console=con, default=True
            )

        if not use_existing:
            journal_payloads = generate_journal(session_data, curr_truth_log, prev_truth_log, manifest)
            upload_journal(journal_payloads, curr_journal)

    except Exception as e:
        logger.error(f"Failed to complete ingest pipeline: {e}")
        print(traceback.format_exc())
