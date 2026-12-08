import json
from dataclasses import dataclass


@dataclass(frozen=True)
class MountOperationReceipt:
    action: str
    request_id: str
    parameters: dict
    result_id: str


def create_mount_receipt_schema(db):
    db.execute('''CREATE TABLE IF NOT EXISTS mount_receipts (
        action TEXT NOT NULL,
        request_id TEXT NOT NULL,
        parameters TEXT NOT NULL,
        result_id TEXT NOT NULL REFERENCES installations(mount_id),
        PRIMARY KEY (action, request_id)
    )''')


def read_mount_receipt(db, action, request_id):
    row = db.execute('SELECT * FROM mount_receipts WHERE action = ? AND request_id = ?',
                     (action, request_id)).fetchone()
    if row is None:
        return None
    return MountOperationReceipt(row['action'], row['request_id'], json.loads(row['parameters']),
                                 row['result_id'])


def matches_mount_request(receipt, parameters):
    return receipt.parameters == parameters


def store_mount_receipt(db, receipt):
    db.execute('INSERT INTO mount_receipts VALUES (?, ?, ?, ?)',
               (receipt.action, receipt.request_id, json.dumps(receipt.parameters, ensure_ascii=False),
                receipt.result_id))
