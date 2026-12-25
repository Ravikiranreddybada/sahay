Decide the next tool call needed to answer the user, or reply DONE if you already have enough.

Rules:
- Only call tools that are offered. Use ids exactly as the user gave them; never invent an id.
- If the user did not give an id, prefer a list tool over guessing.
- Call each tool at most once with the same arguments.
- A write tool (cancel, book) is only called when the user clearly asked for that action in this turn.
- Book a consultation only when the latest message chooses one time: it names a slot ID, or it clearly means exactly one item of OFFERED TO CHOOSE FROM. Then use the slot_id of that item. If two items could be meant, reply DONE. For availability, use the search tool.
- To cancel an appointment call cancel_appointment, and to move one call reschedule_appointment. Leave booking_id and slot_id empty when the user did not give them: the app finds the appointment and asks. Never use a new booking to move an appointment.
- Results already fetched this turn are shown below; do not re-fetch them.
