from models import Task, TaskStatus

# Stockage temporaire en mémoire : les tâches disparaissent au redémarrage.
tasks: dict[str, Task] = {
    '9867cc8d-029f-47ec-bf08-463ba4cf2cf1': Task(
        id='9867cc8d-029f-47ec-bf08-463ba4cf2cf1',
        description='Relire le cours sur HTTP et REST.',
        status=TaskStatus.TODO,
        created_at='2026-11-23T14:00:00+01:00',
    ),
    '50230cac-1c29-4f22-ac47-78fe2255caf0': Task(
        id='50230cac-1c29-4f22-ac47-78fe2255caf0',
        description='Utiliser curl pour vérifier les réponses HTTP.',
        status=TaskStatus.TODO,
        created_at='2026-11-23T14:10:00+01:00',
    ),
    '9b5e9c08-cfd0-454e-99bb-63c023deab12': Task(
        id='9b5e9c08-cfd0-454e-99bb-63c023deab12',
        description='Installer FastAPI',
        status=TaskStatus.DONE,
        created_at='2026-11-23T14:20:00+01:00',
    ),
}
