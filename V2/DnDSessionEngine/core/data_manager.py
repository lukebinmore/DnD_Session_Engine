from DnDSessionEngine.core.kanka import get_kanka_data
from DnDSessionEngine.core.database import save_record, get_record_field, get_records, find_id, find_ref
from DnDSessionEngine.core.kanka_config import KANKA_MODULES
from surrealdb import RecordID
import logging

logger = logging.getLogger(__name__)

KANKA_DB_DIRECT_KEYS = [
    "entity_type",
    "name",
    "entry",
    "type",
    "age",
    "sex",
    "title",
    "size",
    "weight",
    "price",
    "section",
    "role",
]

KANKA_DB_INDIRECT_KEYS = [
    "entity_id",
    "locations",
    "children",
    "traits",
    "creators",
    "members",
    "posts",
]


def gemini_to_kanka(data):
    logger.info("Processing Gemini results for Kanka...")
    results = []

    logger.info("Extracting short hand entity data into appropriate fields...")
    for value in data:
        if value.get("personality"):
            value["personality_name"] = [k for k, v in value["personality"]]
            value["personality_entry"] = [v for k, v in value["personality"]]
            del value["personality"]
        if value.get("appearance"):
            value["appearance_name"] = [k for k, v in value["appearance"]]
            value["appearance_entry"] = [v for k, v in value["appearance"]]
            del value["appearance"]
    logger.info("Short hand entity data extracted into appropriate fields successfully!")

    logger.info("Extracting aliases from entities...")
    for value in data:
        existing_aliases = get_record_field(value.get("id"), "aliases")
        if existing_aliases and value.get("aliases"):
            eid = get_record_field(value.get("id"), "entity_id")

            for a in value.get("aliases"):
                if a in existing_aliases:
                    continue
                results.append(
                    {
                        "url": f"entities/{eid}/entity_assets",
                        "mode": "POST",
                        "payload": {"entity_id": eid, "name": a, "type_id": 3},
                    }
                )
            del value["aliases"]
    logger.info("Aliases extracted from entities successfully!")

    logger.info("Extracting organisation memberships from entities...")
    for value in data:
        if not value.get("members"):
            continue
        for member in value.get("members"):
            member["character_id"] = get_record_field(member.get("character_id"), "kanka_id")
            member["organisation_id"] = get_record_field(value.get("id"), "kanka_id")
            if member.get("parent_id"):
                member["parent_id"] = get_record_field(member.get("parent_id"), "entity_id")
            if not member.get("member_id"):
                results.append(
                    {
                        "url": f"organisations/{member.get("organisation_id")}/organisation_members",
                        "mode": "POST",
                        "payload": member,
                    }
                )
            else:
                member_id = member.pop("member_id")
                results.append(
                    {
                        "url": f"organisations/{member.get("organisation_id")}/organisation_members/{member_id}",
                        "mode": "PATCH",
                        "payload": member,
                    }
                )
        del value["members"]
    logger.info("Organisation memberships extracted from entities successfully!")

    logger.info("Replacing entity references with appropriate data...")
    for value in data:
        if value.get("locations"):
            value["locations"] = [get_record_field(l, "kanka_id") for l in value.get("locations")]

        if value.get("creators"):
            value["creators"] = [get_record_field(c, "entity_id") for c in value.get("creators")]

        if value.get("parent_id"):
            value["parent_id"] = get_record_field(value.get("parent_id"), "entity_id")
    logger.info("Entity references replaced with appropriate data successfully")

    logger.info("Finalising entity payload data...")
    for value in data:
        id = value.pop("id")
        results.append(
            {
                "url": f"{get_record_field(id, "entity_type")}/{get_record_field(id, "kanka_id")}",
                "mode": "PATCH",
                "payload": value,
            }
        )
    logger.info("Entity payload data finalised successfully!")

    logger.info("Gemini results processed for Kanka successfully!")
    return results


def record_ids_to_strings(data):
    if isinstance(data, RecordID):
        return str(data.id)

    if isinstance(data, dict):
        return {record_ids_to_strings(key): record_ids_to_strings(value) for key, value in data.items()}

    if isinstance(data, (list, tuple)):
        return type(data)(record_ids_to_strings(item) for item in data)

    return data


def build_manifest():
    logger.info("Building entity manifest for ai prompts...")
    manifest = ""

    for module in KANKA_MODULES:
        module_records = get_records(entity_type=module)
        if not module_records:
            continue

        manifest += f"{module.upper()}\n"
        for id, record in module_records.items():
            manifest += f" - ID: {id.id} | Name: {record.get("name")} | entity_id: {record.get("entity_id")}"

            if record.get("title"):
                manifest += f" | Title: {record.get("title")}"

            if record.get("aliases"):
                manifest += f" | Aliases: {', '.join(record.get("aliases"))}"

            parent = find_ref("children", id, array=True)
            if parent:
                manifest += (
                    f" | Parent: {get_record_field(parent, 'name')} ({get_record_field(parent, 'entity_type').title()})"
                )

            if record.get("members"):
                members_raw = record.get("members")
                members = []
                for member in members_raw:
                    member_id = member.get("member_id")
                    member_name = get_record_field(member.get("character_id"), "name")
                    member_role = member.get("role")
                    members.append(
                        f"{member_name} (ID: {member_id}){(' (' + member_role + ')') if member_role else ''}"
                    )
                manifest += f" | Members: {', '.join(members)}"

            manifest += "\n"
        manifest += "\n"
    logger.info("Entity manifest built successfully!")
    return manifest


def kanka_to_db(data=None):
    results = {}

    if not data:
        data = get_kanka_data()

    def process_stage_1(record):
        new_record = {}
        new_record["kanka_id"] = record.get("id", None)

        for key in KANKA_DB_DIRECT_KEYS:
            if record.get(key, None):
                new_record[key] = record.get(key)

        if record.get("entity_assets"):
            new_record["aliases"] = []
            for alias in record.get("entity_assets"):
                if not alias.get("_alias"):
                    continue
                new_record["aliases"].append(alias.get("name"))

        if record.get("status"):
            new_record["status"] = record.get("status", {}).get("key")

        if record.get("status_id") and record.get("entity_type") not in KANKA_MODULES:
            new_record["status_id"] = record.get("status_id")

        indirect_keys = {}
        for key in KANKA_DB_INDIRECT_KEYS:
            if record.get(key):
                indirect_keys.update({key: record.get(key)})

        if record.get("entity_type") in KANKA_MODULES:
            new_record["entity_id"] = record.get("entity_id")
        else:
            indirect_keys["entity_id"] = record.get("entity_id")

        if indirect_keys:
            new_record["indirect_keys"] = indirect_keys

        return new_record

    def process_stage_2(record):
        keys = record.pop("indirect_keys", {})

        if record.get("entity_type") not in KANKA_MODULES:
            record["entity_id_ref"] = find_id("entity_id", keys.get("entity_id"))

        if keys.get("character_id"):
            record["character_id"] = find_id("kanka_id", keys.get("character_id"), "characters")

        if keys.get("organisation_id"):
            record["organisation_id"] = find_id("kanka_id", keys.get("organisation_id"), "organisations")

        if keys.get("locations"):
            record["locations"] = []
            for loc in keys.get("locations"):
                record["locations"].append(find_id("kanka_id", loc, "locations"))

        if keys.get("creators"):
            record["creators"] = []
            for cre in keys.get("creators"):
                record["creators"].append(find_id("entity_id", cre))

        if keys.get("children"):
            record["children"] = []
            for chi in keys.get("children"):
                record["children"].append(find_id("kanka_id", chi))

        if keys.get("members"):
            record["members"] = []
            for member in keys.get("members"):
                record["members"].append(
                    {
                        "member_id": member.get("id"),
                        "character_id": find_id("kanka_id", member.get("character_id"), "characters"),
                        "role": member.get("role"),
                        "status_id": member.get("status_id"),
                    }
                )

        if keys.get("traits"):
            record["personality"] = []
            record["appearance"] = []
            for trait in keys.get("traits"):
                record[trait.get("section")].append([trait.get("name"), trait.get("entry")])

        if keys.get("posts"):
            record["posts"] = []
            for post in keys.get("posts"):
                record["posts"].append(
                    {
                        "post_id": post.get("id"),
                        "entry": post.get("entry"),
                        "name": post.get("name"),
                        "created": post.get("created_at"),
                    }
                )

        return record

    if isinstance(data, list):
        for record in data:
            result = process_stage_1(record)
            result = save_record(result)
            results.update(result)
    elif isinstance(data, dict):
        for id, record in data.items():
            result = process_stage_1(record)
            result = save_record(result, id)
            results.update(result)

    for id, record in results.items():
        if record.get("indirect_keys"):
            result = process_stage_2(record)
            record = save_record(result, id, True)
    return results
