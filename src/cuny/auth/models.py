from pydantic import BaseModel


class Credentials(BaseModel):
    """CUNYfirst credentials."""

    username: str
    password: str


class OAAProcessData(BaseModel):
    """Data required for the OAA process step."""

    reqTok: str
    jclient: str = "vfc"
    randomId: int
    tstok: str


class TOTPSubmitData(BaseModel):
    """Payload for TOTP submission."""

    cid: str
    nonce: str
    validationToken: str
    operationType: str = "submit"
    otpValue: str
