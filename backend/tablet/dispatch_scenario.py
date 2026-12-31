"""Deterministic zone/dispatch data for the tablet + big-screen virtual demo.

Only simulation metadata lives here. No real vehicle, cloud or CAN state is used.
"""

PRIORITY = {"HIGH": "紧急", "NORMAL": "普通", "LOW": "低"}
PRIORITY_RANK = {"紧急": 0, "普通": 1, "低": 2}

# Five small sample bands inside the saved sector. Gaps between them are not patrolled.
ZONES = (
    {"id": "A", "name": "A区", "rows": "第18–20排", "firstRow": 18, "lastRow": 20},
    {"id": "B", "name": "B区", "rows": "第22–23排", "firstRow": 22, "lastRow": 23},
    {"id": "C", "name": "C区", "rows": "第27–29排", "firstRow": 27, "lastRow": 29},
    {"id": "D", "name": "D区", "rows": "第30–32排", "firstRow": 30, "lastRow": 32},
    {"id": "E", "name": "E区", "rows": "第34–35排", "firstRow": 34, "lastRow": 35},
)

def zone_for_row(row):
    return next((z for z in ZONES if z["firstRow"] <= row <= z["lastRow"]), None)
