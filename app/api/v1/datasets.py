from uuid import UUID

from fastapi import (
    APIRouter,
    Depends,
    File,
    HTTPException,
    Query,
    UploadFile,
    status,
)
from sqlalchemy.orm import Session

from app.datasets.parser import DatasetImportError
from app.db.session import get_db
from app.schemas.datasets import (
    DatasetCreate,
    DatasetRead,
    DatasetVersionRead,
)
from app.services.dataset_service import (
    DatasetNotFoundError,
    ProjectNotFoundError,
    create_dataset,
    get_dataset,
    get_dataset_version,
    import_dataset_version,
    list_dataset_examples,
    list_dataset_versions,
    list_datasets,
    MAX_IMPORT_SIZE_BYTES,
)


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
    db: Session = Depends(get_db),
):

    try:
        return create_dataset(
            db=db,
            data=data,
        )

    except ProjectNotFoundError as exc:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=str(exc),
        ) from exc


@router.get(
    "",
    response_model=list[DatasetRead],
)
def list_datasets_endpoint(
    project_id: UUID,
    db: Session = Depends(get_db),
):

    return list_datasets(
        db=db,
        project_id=project_id,
    )


@router.get(
    "/{dataset_id}",
    response_model=DatasetRead,
)
def get_dataset_endpoint(
    dataset_id: UUID,
    db: Session = Depends(get_db),
):

    try:
        return get_dataset(
            db=db,
            dataset_id=dataset_id,
        )

    except DatasetNotFoundError as exc:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=str(exc),
        ) from exc


@router.post(
    "/{dataset_id}/versions/import",
    response_model=DatasetVersionRead,
    status_code=status.HTTP_201_CREATED,
)
def import_dataset_version_endpoint(
    dataset_id: UUID,
    file: UploadFile = File(...),
    db: Session = Depends(get_db),
):

    filename = file.filename or ""

    try:
        content = file.file.read(
            MAX_IMPORT_SIZE_BYTES + 1
        )

        if len(content) > MAX_IMPORT_SIZE_BYTES:
            raise HTTPException(
                status_code=status.HTTP_413_REQUEST_ENTITY_TOO_LARGE,
                detail="File exceeds the 10 MB limit.",
            )

        version, example_count = import_dataset_version(
            db=db,
            dataset_id=dataset_id,
            filename=filename,
            file_content=content,
        )

        return DatasetVersionRead(
            id=version.id,
            dataset_id=version.dataset_id,
            version=version.version,
            example_count=example_count,
            created_at=version.created_at,
        )

    except DatasetNotFoundError as exc:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=str(exc),
        ) from exc

    except DatasetImportError as exc:
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
            detail=str(exc),
        ) from exc

    finally:
        file.file.close()


@router.get(
    "/{dataset_id}/versions",
    response_model=list[DatasetVersionRead],
)
def list_dataset_versions_endpoint(
    dataset_id: UUID,
    db: Session = Depends(get_db),
):

    try:
        versions = list_dataset_versions(
            db=db,
            dataset_id=dataset_id,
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

    except DatasetNotFoundError as exc:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=str(exc),
        ) from exc


@router.get(
    "/{dataset_id}/versions/{version_id}/examples",
)
def list_examples_by_dataset_version_endpoint(
    dataset_id: UUID,
    version_id: UUID,
    page: int = Query(default=1, ge=1),
    page_size: int = Query(default=50, ge=1, le=200),
    db: Session = Depends(get_db),
):

    try:
        get_dataset_version(
            db=db,
            dataset_id=dataset_id,
            version_id=version_id,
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

    except DatasetNotFoundError as exc:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=str(exc),
        ) from exc