from datetime import datetime

from app.models import models


def test_delete_service_removes_related_incidents_and_dependencies(client, db_session):
    incident = models.Incident(
        service_name="checkout-api",
        error_type=models.ErrorType.SERVER_500,
        status=models.IncidentStatus.OPEN,
        summary="checkout-api is failing",
    )
    db_session.add(incident)
    db_session.flush()

    db_session.add(
        models.Alert(
            source=models.AlertSource.PROMETHEUS,
            service_name="checkout-api",
            raw_payload={"alertname": "HighErrorRate"},
            incident_id=incident.id,
        )
    )
    db_session.add(
        models.LogEntry(
            incident_id=incident.id,
            service_name="checkout-api",
            error_message="boom",
        )
    )
    db_session.add(
        models.RootCause(
            incident_id=incident.id,
            hypothesis="bad deployment",
            confidence=90,
        )
    )
    db_session.add(
        models.Deployment(
            service_name="checkout-api",
            commit_sha="abc123",
            deployed_at=datetime.utcnow(),
            status=models.DeploymentStatus.SUCCESS,
        )
    )
    db_session.commit()

    response = client.delete("/services/checkout-api")

    assert response.status_code == 200
    assert response.json() == {"deleted": True, "service_name": "checkout-api", "incident_count": 1}

    assert db_session.query(models.Incident).filter(models.Incident.service_name == "checkout-api").count() == 0
    assert db_session.query(models.Alert).filter(models.Alert.service_name == "checkout-api").count() == 0
    assert db_session.query(models.LogEntry).filter(models.LogEntry.service_name == "checkout-api").count() == 0
    assert db_session.query(models.RootCause).join(models.Incident).filter(models.Incident.service_name == "checkout-api").count() == 0
    assert db_session.query(models.Deployment).filter(models.Deployment.service_name == "checkout-api").count() == 0
