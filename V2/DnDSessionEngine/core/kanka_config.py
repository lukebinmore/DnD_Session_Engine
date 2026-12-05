KANKA_MODULES = [
    "characters",
    "locations",
    "organisations",
    "items",
    "events",
    "creatures",
    "journals",
]

KANKA_ENTITY_MODULES = ["characters", "locations", "organisations", "items", "events", "creatures"]

NAME = {
    "type": "string",
    "required": "yes",
    "action": "default",
    "description": "The name representing the entity. Update the actual name when revealled. If the name is revealed, update and add an alias for the previous name.",
}

ALIASES = {
    "type": "array of strings",
    "required": "no",
    "action": "append",
    "description": "A list of aliases used by this entity. e.g. old nic, the great old one, Tash (short for lady umbratash), etc",
}

ENTRY = {
    "type": "string",
    "required": "yes",
    "action": "default",
    "description": "A three paragraph thematic description based on what is known about this entity, split into three sections, each wrapped in <p></p> tags. 1. a thematic description of the entity as a whole, 2. appearance and visual / audio details, 3. key details and identifying facts.",
}

TITLE = {
    "type": "string",
    "required": "yes",
    "action": "default",
    "description": "A short descriptive title for the entity, e.g. Dwarvern Mayor of Whoosville",
}

TYPE = {
    "type": "string",
    "required": "yes",
    "action": "default",
    "description": "A one or two word description of the entity type, e.g. NPC, Town, Capital City, Sword, etc",
}

LOCATIONS = {
    "type": "array of strings",
    "required": "no",
    "action": "append",
    "description": "A list of location ids that are important/relevent to this entity, e.g. hometown of a character, region an organisation operates in, etc. Do not include locations just because they have been visited.",
}

PARENT_ID = {
    "type": "string",
    "required": "no",
    "action": "default",
    "description": "The id of any parent entity. If an event occurs because of or is located in another event, the initial event is the parent. e.g A tavern's parent_id would be the town it's located in.",
}

KANKA_ENTITY_TEMPLATES = {
    "characters": {
        "name": NAME,
        "aliases": ALIASES,
        "entry": ENTRY,
        "title": TITLE,
        "age": {
            "type": "string",
            "required": "no",
            "action": "default",
            "description": "The age of the character (or rough estimate / simple description) if known, e.g. 40, 40ish, hundreds of years old",
        },
        "sex": {
            "type": "string",
            "required": "no",
            "action": "fill if empty",
            "description": "The gender of the character if known, e.g Male, Female, Unisex, Non-Binary, etc",
        },
        "type": TYPE,
        "locations": LOCATIONS,
        "personality": {
            "type": "array of string pairs",
            "required": "yes",
            "action": "default",
            "description": "A list of personality descriptor names and values. e.g. [['attitude', 'Calm and collected'], ['Fears', 'Snakes'], ['Goals', 'To become a king']] etc",
        },
        "appearance": {
            "type": "array of string pairs",
            "required": "yes",
            "action": "default",
            "description": "A list of appearance descriptor names and values. e.g. [['Hair', 'Short and brown'], ['Height', '6ft Tall'], ['Build', 'Heavyset with a barrel chest'], ['Race', 'Pale skinned Human']] etc",
        },
        "status_id": {
            "type": "integer",
            "required": "no",
            "action": "default",
            "description": "The status ID for this entity. 1=Alive, 2=Missing, 3=Deceased",
        },
    },
    "locations": {
        "name": NAME,
        "aliases": ALIASES,
        "entry": ENTRY,
        "title": TITLE,
        "type": TYPE,
        "parent_id": PARENT_ID,
        "status_id": {
            "type": "integer",
            "required": "no",
            "action": "default",
            "description": "The status ID for this entity. 6=Destroyed",
        },
    },
    "organisations": {
        "name": NAME,
        "aliases": ALIASES,
        "entry": ENTRY,
        "type": TYPE,
        "parent_id": PARENT_ID,
        "locations": LOCATIONS,
        "status_id": {
            "type": "integer",
            "required": "no",
            "action": "default",
            "description": "The status ID for this entity. 13=Defunct",
        },
        "members": {
            "type": "array of dictionaries",
            "required": "no",
            "action": "default",
            "description": "A list of dictionary objects for organisation members.",
            "dictionary structure": {
                "member_id": {
                    "type": "integer",
                    "required": "yes if existing, no if new",
                    "action": "default",
                    "description": "The member_id of the organisation member, if it exists. Otherwise, ommit this field.",
                },
                "character_id": {
                    "type": "string",
                    "required": "yes",
                    "action": "fill if empty",
                    "description": "The id of the character.",
                },
                "role": {
                    "type": "string",
                    "required": "yes",
                    "action": "default",
                    "description": "The characters role in the organisation. e.g. Clerk, Henchman, Ring Leader, Accountant, etc.",
                },
                "status_id": {
                    "type": "integer",
                    "required": "yes",
                    "action": "default",
                    "description": "The status id for the member in the organisation. (1 = Active Member, 2 = Past member, 3 = Unkown).",
                },
                "parent_id": {
                    "type": "integer",
                    "required": "no",
                    "action": "default",
                    "description": "The character id of this characters boss in the organisation if known.",
                },
            },
        },
    },
    "items": {
        "name": NAME,
        "aliases": ALIASES,
        "entry": ENTRY,
        "type": TYPE,
        "locations": LOCATIONS,
        "creators": {
            "type": "array of strings",
            "required": "no",
            "action": "default",
            "description": "A list of the ids of any known creators of this item",
        },
        "price": {
            "type": "string",
            "required": "no",
            "action": "default",
            "description": "The price of the item if known",
        },
        "size": {
            "type": "string",
            "required": "no",
            "action": "default",
            "description": "The size of the item if known",
        },
        "weight": {
            "type": "string",
            "required": "no",
            "action": "default",
            "description": "The items weight if known",
        },
    },
    "events": {
        "name": NAME,
        "aliases": ALIASES,
        "entry": ENTRY,
        "type": TYPE,
        "date": {
            "type": "string",
            "required": "no",
            "action": "default",
            "description": "The fictional (not real) date that this event occured if known, e.g. 100 years ago, In centuries past, During Morganah's reign, 5000BC, etc",
        },
        "locations": LOCATIONS,
        "parent_id": PARENT_ID,
    },
    "creatures": {
        "name": NAME,
        "aliases": ALIASES,
        "entry": ENTRY,
        "type": TYPE,
        "parent_id": PARENT_ID,
        "locations": LOCATIONS,
        "status_id": {
            "type": "integer",
            "required": "no",
            "action": "default",
            "description": "The status ID for this entity. 4=Deceased, 5=Extinct",
        },
    },
}
