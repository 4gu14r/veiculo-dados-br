from fastapi import Response
from sqlalchemy import func, select
from sqlalchemy.orm import Session


def paginate_scalars(
    db: Session,
    statement,
    *,
    pagina: int,
    limite: int,
    response: Response,
):
    """Return a page while preserving the existing JSON-array response contract."""
    count_statement = select(func.count()).select_from(statement.order_by(None).subquery())
    total = int(db.scalar(count_statement) or 0)
    items = db.scalars(
        statement.offset((pagina - 1) * limite).limit(limite)
    ).unique().all()
    total_pages = (total + limite - 1) // limite if total else 0

    response.headers["X-Total-Count"] = str(total)
    response.headers["X-Page"] = str(pagina)
    response.headers["X-Page-Limit"] = str(limite)
    response.headers["X-Total-Pages"] = str(total_pages)
    response.headers["Access-Control-Expose-Headers"] = (
        "X-Total-Count, X-Page, X-Page-Limit, X-Total-Pages"
    )
    return items
