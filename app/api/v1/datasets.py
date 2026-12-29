from uuid import UUID

from fastapi import (
    APIRouter,
    File,
    Query,
    Response,
    UploadFile,
    status,
)

from app.api.dependencies import CurrentUser, DbSession
from app.schemas.datasets import (
    DatasetCreate,
    DatasetRead,
    DatasetVersionRead,
)
from app.services.dataset_service import (
    MAX_IMPORT_SIZE_BYTES,
    FileTooLargeError,
    create_dataset,
    delete_dataset,
    get_dataset,
    get_dataset_version,
    import_dataset_version,
    list_dataset_examples,
    list_dataset_versions,
    list_datasets,
)


# Not-found, import-validation and size errors are
# ApplicationErrors, turned into responses by app.main.
router = APIRouter(
    prefix="/datasets",
    tags=["Datasets"],
)


@router.post(
    "",
    response_model=DatasetRead,
    status_code=status.HTTP_201_CREATED,
)
def create_dataset_endpoint(
    data: DatasetCreate,
    db: DbSession,
    user: CurrentUser,
):
    return create_dataset(db=db, data=data, owner_id=user.id)


@router.get(
    "",
    response_model=list[DatasetRead],
)
def list_datasets_endpoint(
    project_id: UUID,
    db: DbSession,
    user: CurrentUser,
):
    return list_datasets(db=db, project_id=project_id, owner_id=user.id)


@router.get(
    "/{dataset_id}",
    response_model=DatasetRead,
)
def get_dataset_endpoint(
    dataset_id: UUID,
    db: DbSession,
    user: CurrentUser,
):
    return get_dataset(db=db, dataset_id=dataset_id, owner_id=user.id)


@router.delete(
    "/{dataset_id}",
    status_code=status.HTTP_204_NO_CONTENT,
)
def delete_dataset_endpoint(
    dataset_id: UUID,
    db: DbSession,
    user: CurrentUser,
):
    """
    Delete a dataset with all its versions and examples.

    - 404 if it does not exist or belongs to another user.
    - 409 (DATASET_IN_USE) if any experiment uses one of its
      versions; the experiments are listed in the details.
    """

    delete_dataset(db=db, dataset_id=dataset_id, owner_id=user.id)

    return Response(status_code=status.HTTP_204_NO_CONTENT)


@router.post(
    "/{dataset_id}/versions/import",
    response_model=DatasetVersionRead,
    status_code=status.HTTP_201_CREATED,
)
def import_dataset_version_endpoint(
    dataset_id: UUID,
    db: DbSession,
    user: CurrentUser,
    file: UploadFile = File(...),
):

    filename = file.filename or ""

    try:
        # Read at most one byte past the limit, so an oversized
        # upload is never held in memory in full.
        content = file.file.read(
            MAX_IMPORT_SIZE_BYTES + 1
        )

        if len(content) > MAX_IMPORT_SIZE_BYTES:
            raise FileTooLargeError("File exceeds the 10 MB limit.")

        version, example_count = import_dataset_version(
            db=db,
            dataset_id=dataset_id,
            filename=filename,
            file_content=content,
            owner_id=user.id,
        )

        return DatasetVersionRead(
            id=version.id,
            dataset_id=version.dataset_id,
            version=version.version,
            example_count=example_count,
            created_at=version.created_at,
        )

    finally:
        file.file.close()


@router.get(
    "/{dataset_id}/versions",
    response_model=list[DatasetVersionRead],
)
def list_dataset_versions_endpoint(
    dataset_id: UUID,
    db: DbSession,
    user: CurrentUser,
):
    versions = list_dataset_versions(
        db=db,
        dataset_id=dataset_id,
        owner_id=user.id,
    )

    return [
        DatasetVersionRead(
            id=version.id,
            dataset_id=version.dataset_id,
            version=version.version,
            example_count=count,
            created_at=version.created_at,
        )
        for version, count in versions
    ]


@router.get(
    "/{dataset_id}/versions/{version_id}/examples",
)
def list_examples_by_dataset_version_endpoint(
    dataset_id: UUID,
    version_id: UUID,
    db: DbSession,
    user: CurrentUser,
    page: int = Query(default=1, ge=1),
    page_size: int = Query(default=50, ge=1, le=200),
):
    get_dataset_version(
        db=db,
        dataset_id=dataset_id,
        version_id=version_id,
        owner_id=user.id,
    )

    examples, total = list_dataset_examples(
        db=db,
        version_id=version_id,
        page=page,
        page_size=page_size,
    )

    return {
        "items": [
            {
                "id": example.id,
                "external_id": example.external_id,
                "input": example.input,
                "reference_answer": example.reference_answer,
                "reference_context": example.reference_context,
                "reference_doc_ids": example.reference_doc_ids,
                "metadata": example.metadata_,
                "created_at": example.created_at,
            }
            for example in examples
        ],
        "pagination": {
            "page": page,
            "page_size": page_size,
            "total": total,
            "total_pages": (
                (total + page_size - 1) // page_size
            ),
        },
    }
