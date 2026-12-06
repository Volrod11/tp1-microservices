# Spécification — Intégration Google Calendar

Une personne connectée peut planifier une de ses tâches et choisir **Ajouter à mon agenda**. Elle indique une date, une heure de début avec fuseau horaire et une durée. Par exemple, « Réviser le TP » devient un événement de 30 minutes dans son agenda principal.

## Autorisation

Le service de tâches vérifie le JWT et que la tâche appartient à l'utilisateur. Lors du premier ajout, le service d'authentification demande au même compte Google l'autorisation `https://www.googleapis.com/auth/calendar.events.owned`. Les jetons Google restent côté serveur. Un refus laisse la tâche disponible dans la todolist. [Permissions Google Calendar](https://developers.google.com/workspace/calendar/api/auth#calendar-api-scopes)

## Synchronisation

La todolist fait foi. Le service crée l'événement dans l'agenda principal avec la description de la tâche comme titre et les horaires choisis. Il conserve l'identifiant de l'événement pour le retrouver. Une modification de la description ou de l'horaire met à jour cet événement. La suppression de la tâche supprime aussi l'événement associé. Les changements faits directement dans Google Calendar ne sont pas répercutés dans la todolist. [Création d'événements dans Google Calendar](https://developers.google.com/workspace/calendar/api/guides/create-events)

Si Google est indisponible, la modification locale est conservée et la synchronisation reste en attente. Le service garde durablement les opérations à reprendre, y compris les suppressions, et réutilise un identifiant d'événement stable pour éviter les doublons en cas de nouvelle tentative. Si l'autorisation est révoquée, l'utilisateur doit reconnecter son agenda.

## Critères d'acceptation

- Un ajout répété de la même tâche crée un seul événement.
- Une modification ou une suppression se répercute sur l'événement associé.
- Un autre utilisateur ne peut pas synchroniser la tâche.
