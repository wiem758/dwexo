
from contextlib import asynccontextmanager

from fastapi import FastAPI

from mcp_server.routers.expense_analysis import (
    router as expense_analysis_router,
)
from mcp_server.routers.fraud_detection import (
    router as fraud_detection_router,
)
from mcp_server.routers.budget_variance import (
    router as budget_variance_router,
)
from mcp_server.routers.foreign_currency import (
    router as foreign_currency_router,
)
from mcp_server.routers.prepayment_invoice import (
    router as prepayment_invoice_router,
)
from mcp_server.routers.maturities import (
    router as maturities_router,
)
from mcp_server.routers.priorite_factures import (
    router as priorite_factures_router
)
from mcp_server.routers.tax_declaration import (
    router as tax_declaration_router,
)
from mcp_server.services.database import engine, init_db


@asynccontextmanager
async def lifespan(app: FastAPI):
    await init_db()
    yield
    await engine.dispose()


app = FastAPI(
    title="DWEXO MCP Server",
    lifespan=lifespan,
)

app.include_router(
    priorite_factures_router
)
app.include_router(
    expense_analysis_router
)
app.include_router(
    fraud_detection_router
)
app.include_router(
    budget_variance_router
)
app.include_router(
    foreign_currency_router
)
app.include_router(
    prepayment_invoice_router
)
app.include_router(
    maturities_router
)
app.include_router(
    tax_declaration_router
)
