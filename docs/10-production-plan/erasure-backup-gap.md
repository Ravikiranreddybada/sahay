# Erasure and backup retention

Deleting conversation history removes live checkpoints and traces. It does not
rewrite immutable database snapshots or point-in-time recovery copies. Aurora's
configured retention is seven days, so an erased record in a backup can remain
until that backup expires (up to seven days after deletion). The erasure API
reports this window to the requester. A restored backup must be brought forward
with the current deletion records before serving users.

This is the documented retention limit, not an immediate purge guarantee. Human
privacy review must confirm the wording and the operational restore procedure.
