# seed.py
import os
import sys
from pathlib import Path

from dotenv import load_dotenv, set_key
from box_sdk_gen import (
    BoxAPIError,
    BoxClient,
    CreateCollaborationAccessibleBy,
    CreateCollaborationAccessibleByTypeField,
    CreateCollaborationItem,
    CreateCollaborationItemTypeField,
    CreateCollaborationRole,
    CreateFolderParent,
    CreateMetadataTemplateFields,
    CreateMetadataTemplateFieldsTypeField,
    GetMetadataTemplateScope,
    UploadFileAttributes,
    UploadFileAttributesParentField,
)

from box_client import get_box_client
from make_sample_photo import OUTPUT as SAMPLE_PHOTO_NAME, build_jpeg

load_dotenv()

ENV_FILE = Path(".env")
SAMPLE_PHOTO = Path(SAMPLE_PHOTO_NAME)
FOLDER_NAME = "Photos"
TEMPLATE_KEY = "imageMetadata"
TEMPLATE_DISPLAY_NAME = "Image Metadata"
ALREADY_COLLABORATOR_CODES = {"user_already_collaborator", "conflict"}

TEMPLATE_FIELDS = [
    CreateMetadataTemplateFields(
        type=CreateMetadataTemplateFieldsTypeField.DATE,
        key="datetime",
        display_name="Date/Time",
    ),
    CreateMetadataTemplateFields(
        type=CreateMetadataTemplateFieldsTypeField.STRING,
        key="cameraMake",
        display_name="Camera Make",
    ),
    CreateMetadataTemplateFields(
        type=CreateMetadataTemplateFieldsTypeField.FLOAT,
        key="imageWidth",
        display_name="Image Width",
    ),
    CreateMetadataTemplateFields(
        type=CreateMetadataTemplateFieldsTypeField.FLOAT,
        key="imageHeight",
        display_name="Image Height",
    ),
    CreateMetadataTemplateFields(
        type=CreateMetadataTemplateFieldsTypeField.FLOAT,
        key="iso",
        display_name="ISO",
    ),
    CreateMetadataTemplateFields(
        type=CreateMetadataTemplateFieldsTypeField.STRING,
        key="colorProfile",
        display_name="Color Profile",
    ),
    CreateMetadataTemplateFields(
        type=CreateMetadataTemplateFieldsTypeField.STRING,
        key="rights",
        display_name="Rights",
    ),
    CreateMetadataTemplateFields(
        type=CreateMetadataTemplateFieldsTypeField.STRING,
        key="creator",
        display_name="Creator",
    ),
]


def list_folder_items(client: BoxClient, folder_id: str) -> list:
    items, marker = [], None
    while True:
        page = client.folders.get_folder_items(
            folder_id, usemarker=True, marker=marker, limit=1000
        )
        items.extend(page.entries or [])
        marker = page.next_marker
        if not marker:
            return items


def get_or_create_folder(client: BoxClient, name: str) -> str:
    for item in list_folder_items(client, "0"):
        if item.type.value == "folder" and item.name == name:
            print(f"Using existing folder: {name} (ID: {item.id})")
            return item.id
    folder = client.folders.create_folder(name, CreateFolderParent(id="0"))
    print(f"Created folder: {name} (ID: {folder.id})")
    return folder.id


def ensure_sample_photo() -> None:
    if SAMPLE_PHOTO.exists():
        return
    SAMPLE_PHOTO.write_bytes(build_jpeg())
    print(f"Generated {SAMPLE_PHOTO}")


def upload_sample_photo(client: BoxClient, folder_id: str) -> None:
    existing = {item.name for item in list_folder_items(client, folder_id)}
    if SAMPLE_PHOTO.name in existing:
        print(f"File {SAMPLE_PHOTO.name} already exists in folder {folder_id}")
        return
    with SAMPLE_PHOTO.open("rb") as file:
        client.uploads.upload_file(
            UploadFileAttributes(
                name=SAMPLE_PHOTO.name,
                parent=UploadFileAttributesParentField(id=folder_id),
            ),
            file,
        )
    print(f"Uploaded {SAMPLE_PHOTO.name} to folder {folder_id}")


def share_folder_with_user(client: BoxClient, folder_id: str, login: str) -> None:
    try:
        client.user_collaborations.create_collaboration(
            CreateCollaborationItem(
                type=CreateCollaborationItemTypeField.FOLDER, id=folder_id
            ),
            CreateCollaborationAccessibleBy(
                type=CreateCollaborationAccessibleByTypeField.USER, login=login
            ),
            CreateCollaborationRole.EDITOR,
        )
        print(f"Added {login} to folder {folder_id} as editor")
    except BoxAPIError as error:
        if error.response_info.code not in ALREADY_COLLABORATOR_CODES:
            raise
        print(f"{login} already has access to folder {folder_id}")


def get_or_create_template(client: BoxClient) -> str:
    try:
        client.metadata_templates.create_metadata_template(
            scope="enterprise",
            display_name=TEMPLATE_DISPLAY_NAME,
            template_key=TEMPLATE_KEY,
            fields=TEMPLATE_FIELDS,
        )
        print(f"Created metadata template: {TEMPLATE_DISPLAY_NAME} ({TEMPLATE_KEY})")
        return TEMPLATE_KEY
    except BoxAPIError as error:
        if error.response_info.status_code not in {409, 400}:
            raise
        client.metadata_templates.get_metadata_template(
            GetMetadataTemplateScope.ENTERPRISE, TEMPLATE_KEY
        )
        print(
            f"Using existing metadata template: {TEMPLATE_DISPLAY_NAME} ({TEMPLATE_KEY})"
        )
        return TEMPLATE_KEY


def main() -> None:
    if not ENV_FILE.exists():
        sys.exit("Copy .env.example to .env and fill in CCG credentials before you run seed.py.")

    user_login = os.getenv("BOX_USER_LOGIN")
    if not user_login:
        sys.exit("Set BOX_USER_LOGIN in .env before you run seed.py.")

    client = get_box_client()

    print(f"== {FOLDER_NAME} folder ==")
    folder_id = get_or_create_folder(client, FOLDER_NAME)
    ensure_sample_photo()
    upload_sample_photo(client, folder_id)
    share_folder_with_user(client, folder_id, user_login)

    print(f"\n== {TEMPLATE_DISPLAY_NAME} template ==")
    template_key = get_or_create_template(client)

    set_key(ENV_FILE, "BOX_FOLDER_ID", folder_id, quote_mode="never")
    set_key(ENV_FILE, "BOX_METADATA_TEMPLATE_KEY", template_key, quote_mode="never")

    print(f"\nWrote BOX_FOLDER_ID and BOX_METADATA_TEMPLATE_KEY to {ENV_FILE}.")
    print("Next, run: python process.py")


if __name__ == "__main__":
    main()
