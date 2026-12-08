class Problem(Exception):
    def __init__(self, status_code, code, **details):
        super().__init__(code)
        self.status = status_code
        self.body = {'error': code, **details}


def object_body(value, field='body'):
    if not isinstance(value, dict):
        raise Problem(400, 'invalid_object', field=field)
    return value


def label(value, field):
    if not isinstance(value, str) or not value.strip():
        raise Problem(400, 'invalid_text', field=field)
    try:
        value.encode('utf-8')
    except UnicodeEncodeError:
        raise Problem(400, 'invalid_text', field=field) from None
    return value.strip()


def face(value, field):
    if value not in ('front', 'back'):
        raise Problem(400, 'invalid_face', field=field)
    return value
