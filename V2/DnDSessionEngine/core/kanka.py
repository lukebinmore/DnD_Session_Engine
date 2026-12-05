from DnDSessionEngine.core.theme import con
from DnDSessionEngine.core.config import load_config
from DnDSessionEngine.core.helpers import dump_to_file, read_json_file
from DnDSessionEngine.core.kanka_config import KANKA_MODULES
import requests
import json
import time
import os
import logging

from rich.pretty import pprint

logger = logging.getLogger(__name__)

KANKA_RATE_LIMIT_DELAY = 30
KANKA_URL_BASE = "https://api.kanka.io/1.0/campaigns/"
KANKA_HEADERS = {"Accept": "application/json", "Authorization": "Bearer ", "Content-Type": "application/json"}

kanka_url = KANKA_URL_BASE


def get_kanka_data(kanka_modules=KANKA_MODULES):
    if isinstance(kanka_modules, str):
        kanka_modules = [kanka_modules]
    campaign_data = []
    logger.info("Pulling entities from campaign...")
    with con.status("[highlight]Downloading...[/]", spinner="point"):
        for module in kanka_modules:
            try:
                records = kanka_get(f"{module}?related=1")
                for record in records:
                    record["entity_type"] = module
                    campaign_data.append(record)
            except Exception as e:
                logger.error(f"Could not load module '{module}'")
                raise e
    logger.info("Entities pulled successfully!")

    return campaign_data


def kanka_post(url="", raw_data=None, timeout=10.0, mode="POST", *args, **kwargs):
    url = kanka_url + url

    upload = requests.post if mode == "POST" else requests.patch if mode == "PATCH" else requests.put
    while True:
        data = json.dumps(raw_data, default=str)
        try:
            response = upload(url=url, headers=KANKA_HEADERS, data=data, timeout=timeout, *args, **kwargs)
            response.raise_for_status()

            if response.ok:
                break
        except requests.exceptions.HTTPError as e:

            processed = process_http_error(e, raw_data)
            if not isinstance(processed, bool):
                raw_data = processed
            if not processed:
                raise e

    return response.json().get("data", {})


def kanka_get(url="", timeout=10.0, *args, **kwargs):
    next_url = kanka_url + url
    all_data = []
    while next_url:
        try:
            response = requests.get(url=next_url, headers=KANKA_HEADERS, timeout=timeout, *args, **kwargs)
            response.raise_for_status()
            payload = response.json()
            data = payload.get("data")

            if not isinstance(data, list):
                return data

            all_data.extend(data)
            next_url = payload.get("link", {}).get("next")
        except requests.exceptions.HTTPError as e:
            if not process_http_error(e):
                raise e

    return all_data


def process_http_error(error, obj=None):
    if error.response is None or not error.response.status_code:
        pprint(error)
        return False

    status_code = error.response.status_code
    if status_code == 429:
        delay = KANKA_RATE_LIMIT_DELAY
        with con.status(spinner="point") as status:
            for _ in range(1, delay + 1):
                status.update(f"[warning]Kanka rate limit exceeded! Waiting for {delay} seconds before retry...[/]")
                time.sleep(1)
                delay += -1
        return True
    if status_code == 422:
        logger.error("Upload Failed, incorrect payload format!")
        pprint(error.response.json())
        if obj:
            dump_to_file(obj, "PAYLOAD.json")
            con.print("Payload saved to 'PAYLOAD.json'.", style="highlight")
            con.print(
                "Please update and save the file and press enter. if the payload is not fixable, enter any value: ",
                style="menu.key",
            )
            response = input()
            if not response:
                obj = read_json_file("PAYLOAD.json")
                os.remove("PAYLOAD.json")
                return obj
            return False
    else:
        print(error)
    return False


def initialise_kanka():
    logger.info("Initialising Kanka...")
    KANKA_HEADERS["Authorization"] += load_config("Kanka Token")
    global kanka_url
    kanka_url += f"{load_config("Kanka Campaign ID")}/"

    try:
        response = kanka_get()
        logger.info(f"Kanka API token verified successfully! Campaign: {response['name']}")
        logger.info("Initialising Kanka, Done!")
    except Exception as e:
        logger.error("Failed to initialise Kanka!")
        raise e
