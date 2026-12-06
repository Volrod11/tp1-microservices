import asyncio
import json

#Disctionnaire de queue pour chaque utilisateurs. Un utilisateur peut avoir plusieurs queues car il peut etre connecté sur plusieurs appareils
#{
#    "toto": [queue1, queue2],
#    "tata": [queue3]
#}
subscribers = {}

"""
Fonction qui crée une file d'attente pour une connexion SSE, puis attends et transmet les événements destinés à l'utilisateur connecté
"""
async def stream_events(user_id):
    #crée le nouvelle queue
    queue = asyncio.Queue()

    #associe la queue a un utilisateur
    subscribers.setdefault(user_id, []).append(queue)

    #renvoie les taches de la queue
    try:
        while True:
            event = await queue.get()
            yield f"data: {json.dumps(event)}\n\n"

    #supprime la queue
    finally:
        subscribers[user_id].remove(queue)

        if not subscribers[user_id]:
            del subscribers[user_id]


"""Fonction qui enregistre les evenements sur les tâches dans les queues du user"""
async def publish(user_id, event_type, data):
    event = {
        "type": event_type,
        "data": data
    }

    for queue in subscribers.get(user_id, []):
        await queue.put(event)