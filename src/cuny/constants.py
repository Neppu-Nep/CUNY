class CUNYFIRST:
    """CUNYfirst portal URLs."""

    BASE_URL = "https://home.cunyfirst.cuny.edu"
    PING_URL = f"{BASE_URL}/psc/cnyihprd/?cmd=ping"
    PORTAL_DOWN_URL = "http://portaldown.cuny.edu/cunyfirst/"


class AUTH:
    """Authentication service URLs (Oracle Access Manager)."""

    BASE_URL = "https://ssologin.cuny.edu"
    SUBMIT_URL = f"{BASE_URL}/oam/server/auth_cred_submit"
    OAA_AUTH_URL = f"{BASE_URL}/oaa/rui/authn/v1"
    OAA_PROCESS_URL = f"{BASE_URL}/oaa/rui/authn/v1/process"
    OAA_REDIRECT_URL = f"{BASE_URL}/oaa/rui/authn/v1/ret"
    OAA_TOTP_URL = f"{BASE_URL}/oaa-totp-factor/login/v1"


class SCHEDULE_BUILDER:
    """Schedule Builder service URLs."""

    BASE_URL = "https://sb.cunyfirst.cuny.edu"
    MAIN_URL = "https://cssa.cunyfirst.cuny.edu/psc/cnycsprd/EMPLOYEE/SA/s/WEBLIB_VSB.TRANSFER_FUNCS.FieldFormula.IScript_RedirectVSBuilder?INSTITUTION=LAG01"
    PAGE_URL = f"{BASE_URL}/criteria.jsp"
    PING_URL = f"{BASE_URL}/realtime.jsp"
    SUGGESTION_URL = f"{BASE_URL}/api/courses/suggestions"
    CLASS_DATA_URL = f"{BASE_URL}/api/class-data"
    SEARCH_URL = f"{BASE_URL}/api/string-to-filter"
    ENROLLMENT_STATE_URL = f"{BASE_URL}/api/getEnrollmentState"
    ENROLL_OPTIONS_URL = f"{BASE_URL}/api/enroll-options"
    PERFORM_ACTION_URL = f"{BASE_URL}/api/perform-action"


class BRIGHTSPACE:
    """Brightspace/D2L service URLs."""

    BASE_URL = "https://brightspace.cuny.edu"
    SAML_LOGIN_URL = f"{BASE_URL}/d2l/lp/auth/login/samlLogin.d2l"
    XSRF_TOKENS_URL = f"{BASE_URL}/d2l/lp/auth/xsrf-tokens"
    TOKEN_URL = f"{BASE_URL}/d2l/lp/auth/oauth2/token"

    LP_API_VERSION = "1.56"
    LE_API_VERSION = "1.91"

    # LP API
    WHOAMI_URL = f"{BASE_URL}/d2l/api/lp/{LP_API_VERSION}/users/whoami"
    MY_ENROLLMENTS_URL = f"{BASE_URL}/d2l/api/lp/{LP_API_VERSION}/enrollments/myenrollments/"
    ACTIVITY_FEED_URL = f"{BASE_URL}/d2l/api/lp/{LP_API_VERSION}/feed/"

    # LE API
    ALL_GRADES_URL_TEMPLATE = f"{BASE_URL}/d2l/api/le/{LE_API_VERSION}/{{org_unit_id}}/grades/"
    MY_GRADES_URL_TEMPLATE = f"{BASE_URL}/d2l/api/le/{LE_API_VERSION}/{{org_unit_id}}/grades/values/myGradeValues/"
    COURSE_NEWS_URL_TEMPLATE = f"{BASE_URL}/d2l/api/le/{LE_API_VERSION}/{{org_unit_id}}/news/"


class DEGREEWORKS:
    """DegreeWorks service URLs."""

    MAIN_URL = "https://landingpageprod.cuny.edu/land/main.jsp"


__all__ = [
    "CUNYFIRST",
    "AUTH",
    "SCHEDULE_BUILDER",
    "BRIGHTSPACE",
    "DEGREEWORKS",
]
