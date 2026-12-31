import os
import pytest
from fastapi.testclient import TestClient

os.environ["DATABASE_URL"] = "sqlite:///./test_agentops.db"
os.environ["API_KEY"] = "test-secret"

from app.db.session import Base, engine, SessionLocal  # noqa: E402
from app.models.trace import Trace  # noqa: E402,F401
from app.models.evaluation import Evaluation  # noqa: E402,F401
from app.models.tenant import Tenant, ApiCredential  # noqa: E402,F401
from app.services.security import DEFAULT_TENANT_ID  # noqa: E402
from app.main import app  # noqa: E402


@pytest.fixture
def client():
    Base.metadata.drop_all(bind=engine)
    Base.metadata.create_all(bind=engine)
    with SessionLocal() as db:
        db.add(Tenant(id=DEFAULT_TENANT_ID, name="default"))
        db.commit()
    with TestClient(app) as test_client:
        yield test_client
