"""RadiKaryo website: upload or paste SDD/SDR data, then open the karyogram viewer or download the summary file.

Local testing:  python main.py                       (then open http://localhost:5001)
On the server:  gunicorn -k uvicorn_worker.UvicornWorker main:app   (see DEPLOY.md)
"""

import asyncio
import json
import re
import secrets
import subprocess
from datetime import date
from pathlib import Path

from fasthtml.common import *
from starlette.responses import FileResponse, PlainTextResponse

from app.config import (BASE_DIR, DEVELOPMENT, KEEP_MINUTES, MAX_INPUT_MB, MAX_JOBS, PORT, RADIKARYO_PATH, SECRET_KEY,
                        SOCKET_PATH, TIMEOUT_SECONDS, WORKERS)
from app.helpers import get_html_file, get_summary, get_user_folder, prepare_temp_folder, safe_filename
from RadiKaryo.radikaryo import run_radikaryo

MAX_INPUT_BYTES = MAX_INPUT_MB * 1024 * 1024
MAX_ANNOTATION_MB = 5                                # User-defined cytoband/centromere file (UCSC ones are < 100 kB)
MAX_ANNOTATION_BYTES = MAX_ANNOTATION_MB * 1024 * 1024
# Genome choices under "Choose Genome Build" (the form's values), each turned into radikaryo's option in
# RadiKaryo/radikaryo.py
GENOMES = ("hs1", "hg38", "hg19", "metacentric", "user")

# Shown at the bottom of the page.
AUTHOR = "Samy Boutros"
LAB_NAME = "Kildea Lab"
LAB_URL = "https://kildealab.com"
GITHUB_URL = "https://github.com/kildealab/RadiKaryo"
# Demo data: the "Choose Demo SDD/SDR" buttons run these example files (outside static/, so only /run reads them)
EXAMPLES_DIR = BASE_DIR / "RadiKaryo" / "executable" / "examples"
DEMOS = {"sdd": EXAMPLES_DIR / "exampleSDD.txt", "sdr": EXAMPLES_DIR / "exampleSDR.txt"}

# Funder logos in the footer: (file in static/funders/, name shown to screen readers and on hover)
FUNDERS = [
    ("nserc.png", "Natural Sciences and Engineering Research Council of Canada (NSERC)"),
    ("frq.png", "Fonds de recherche du Québec"),
    ("msss.png", "Ministère de la Santé et des Services sociaux du Québec"),
]
# Pictures of the page, all in static/images/:
# banner at the top of the page, "RadiKaryo" as ASCII art. It replaces the title text; the alt text keeps the name
# readable for screen readers and search engines.
BANNER_FILE = "images/ascii-art-text.png"
FAVICON_FILE = "images/favicon.ico"                 # Browser tab icon (16, 32, 48 and 64 px)
GITHUB_ICON_FILE = "images/GitHub-Mark-32px.png"    # GitHub logo in front of the footer's GitHub link
# Logo under "Hosted by" in the footer: (file, name shown to screen readers and on hover)
HOST = ("images/drac_banner.webp", "Digital Research Alliance of Canada")
GUIDE_FILE = BASE_DIR / "guide.md"                 # The "How to use" section, written in Markdown


def last_updated():
    """Date of the newest website file. A git pull touches only the files that changed, so this is the date of the
    last update on the server, with nothing to remember to edit by hand."""
    files = [BASE_DIR / "main.py", GUIDE_FILE, *(BASE_DIR / "app").glob("*.py"), *(BASE_DIR / "static").iterdir()]
    newest = max(f.stat().st_mtime for f in files if f.is_file())
    return date.fromtimestamp(newest).strftime("%B %-d, %Y")       # e.g. November 12, 2026


LAST_UPDATED = last_updated()                                       # Worked out once, when the site starts


def static_version(name):
    """Returns the modification time of a file in static/ as a number, added to its address (style.css?v=...).
    When the file changes, the address changes, so browsers load the new file instead of an old cached copy.
    Changes nothing."""
    path = BASE_DIR / "static" / name
    return int(path.stat().st_mtime) if path.is_file() else 0


def radikaryo_version():
    """Asks the radikaryo executable for its version ("radikaryo -v" prints e.g. "RadiKaryo v1.9") and returns just
    the number, e.g. "1.9", so the footer always matches the program the site runs. Returns None if the executable
    is missing or does not answer; the page then leaves the version line out. Changes nothing."""
    try:
        result = subprocess.run([str(RADIKARYO_PATH), "-v"], capture_output=True, text=True, timeout=10)
    except (OSError, subprocess.TimeoutExpired):
        return None
    text = result.stdout.strip()
    return text.split(" v", 1)[1] if result.returncode == 0 and text.startswith("RadiKaryo v") else None


RADIKARYO_VERSION = radikaryo_version()                             # Asked once, when the site starts

# static_path: only files in static/ are served (FastHTML's default would serve files from the project folder itself).
# secret_key: signs the session cookie that holds the CSRF token (see csrf_token below). Set SECRET_KEY in .env on
# the server, so the cookie stays valid when the site restarts; without it a random key is made at every start.
# sess_https_only: on the server the site is https only, so the browser never sends the cookie over plain http.
app, rt = fast_app(
    static_path=str(BASE_DIR / "static"),
    secret_key=SECRET_KEY or secrets.token_hex(32),
    sess_https_only=not DEVELOPMENT,
    same_site="strict",
    hdrs=(Link(rel="stylesheet", href=f"/style.css?v={static_version('style.css')}"),
          # Browser tab icon; ?v= makes browsers fetch a changed icon again
          Link(rel="icon", href=f"/{FAVICON_FILE}?v={static_version(FAVICON_FILE)}", type="image/x-icon")),
)

job_slots = asyncio.Semaphore(MAX_JOBS)


# ------------------------------------------
# Input page
# ------------------------------------------
# ------------------------------------------
# CSRF protection
# ------------------------------------------
# Every visitor gets a random token, kept in their signed session cookie. The page gives it to htmx, which sends it
# with the form in the X-CSRF-Token header. /run only accepts a form whose header matches the cookie, so another
# website cannot make a visitor's browser send data to /run behind their back.
CSRF_HEADER = "X-CSRF-Token"


def csrf_token(session):
    if "csrf" not in session:
        session["csrf"] = secrets.token_urlsafe(32)
    return session["csrf"]


def csrf_ok(req):
    expected = req.session.get("csrf", "")
    sent = req.headers.get(CSRF_HEADER, "")
    return bool(expected) and secrets.compare_digest(sent, expected)


def choice(name, value, text, checked=False):
    return Label(Input(type="radio", name=name, value=value, checked=checked), text)


@rt('/', methods=['GET'])
def get(session):
    # guide.md is plain Markdown: edit it like a README. The browser turns it into formatted text (MarkdownJS),
    # so no extra Python package is needed. The file is read on every visit, so an edit shows at once.
    guide_text = GUIDE_FILE.read_text(encoding="utf-8") if GUIDE_FILE.is_file() else "The guide is not written yet."
    return Title("RadiKaryo - Radiation-Affected DNA Illustrated with Karyograms"), MarkdownJS(), Main(
        Header(
            Div(
                H1(Img(src=f"/{BANNER_FILE}", alt="RadiKaryo", cls="banner"),
                   Small("Radiation-Affected DNA Illustrated with Karyograms")),
            ),
            cls="site-header",
        ),
        # Collapsible: closed when the page opens, so the form stays near the top. Click the heading to open it.
        # Add open=True to Details(...) to have it open by default instead.
        Section(
            Details(
                Summary(H2("How to use"), Span(cls="hint")),          # The hint text is set in style.css
                Div(guide_text, cls="marked guide"),
            ),
            id="how-to-use",
        ),
        Section(
            H2("Input SDD or SDR files"),
            P("Upload or paste Standard for DNA Damage (SDD) or Standard for DNA Repair (SDR) data to see one karyogram "
              f"per cell, and download the summary file. Limit: {MAX_INPUT_MB} MB.", cls="lead"),
            Form(hx_post="/run", hx_target="#result", hx_disabled_elt="find button", hx_indicator="#busy",
                 hx_headers=json.dumps({CSRF_HEADER: csrf_token(session)}))(
                # The SDD/SDR file, with no title of its own (it sits under "Input SDD or SDR files"). SDD is chosen when
                # the page opens; RadiKaryo never guesses the file type, and stops with "Expected an SDR file, but the
                # file given is an SDD file" when the choice is wrong.
                Fieldset(
                    Div(choice("input_file_type", "sdd", "SDD (DNA damage)", checked=True),
                        choice("input_file_type", "sdr", "SDR (DNA mutations)"),
                        cls="choices"),
                    Div("Drop an SDD/SDR file here, or ",
                        Input(type="file", name="file_data", id="file", accept=".txt,.sdd,.sdr"),
                        Div(Span("No file? Try an example:"),
                            # Plain buttons, not submit buttons: input.js only fills in the form with the example;
                            # the visitor then clicks "Draw karyograms".
                            Button("Choose Demo SDD", type="button", value="sdd", cls="secondary outline"),
                            Button("Choose Demo SDR", type="button", value="sdr", cls="secondary outline"),
                            cls="demo-buttons"),
                        # Third row, set apart from the demo buttons: empties the chosen file and the paste box (input.js)
                        Div(Button("Clear", type="button", id="clear-data", cls="secondary outline clear-button"),
                            cls="clear-row"),
                        # Which example is in the paste box (set by input.js, emptied when the text is edited), so
                        # the run's files are named after it (exampleSDD...) instead of "pasted".
                        Input(type="hidden", name="demo", id="demo", value=""),
                        id="drop"),
                    # Red line shown by input.js when the box holds the other file type than the one chosen above
                    P(id="data-warning", cls="type-warning", role="alert", hidden=True),
                    Textarea(name="data_text", id="text", rows=10, placeholder="...or paste the file contents here"),
                    Small("A chosen file is shown in the text box; editing the box uses your text instead."),
                ),
                # "Choose Genome Build": where the centromeres (and cytobands) come from; Human T2T-CHM13v2.0 is chosen when the
                # page opens. First row: the three built-in human builds (left, centre, right); second row: Metacentric and
                # User-defined, each between two of them (layout in style.css). "User-defined" opens the panel below
                # (input.js shows and hides it), for one UCSC-style cytoband or centromere file.
                # Heading styled like "Input SDD or SDR files" (style.css .form-heading)
                H2("Choose Genome Build", cls="form-heading"),
                Fieldset(
                    Div(choice("genome", "hs1", "Human - Genome build T2T\u2011CHM13v2.0 (hs1) (2022)",   # \u2011: hyphen that never breaks the line
                               checked=True),
                        choice("genome", "hg38", "Human - Genome build GRCh38 (hg38) (2013)"),
                        choice("genome", "hg19", "Human - Genome build GRCh37 (hg19) (2009)"),
                        choice("genome", "metacentric", "Metacentric (no cytobands)"),   # Centromeres at 50% of each chromosome's length
                        choice("genome", "user", "User-defined (your own centromere/cytoband txt files)"),
                        cls="choices genomes"),
                    Div(
                        Div("Your file is a:", cls="kind-title"),
                        Div(choice("annotation_kind", "cytoband", "Cytoband file (centromeres + cytobands)",
                                   checked=True),       # Ticked when "User-defined" is chosen
                            choice("annotation_kind", "centromere", "Centromere file (centromeres only)"),
                            cls="choices"),
                        Div("Drop a cytoband or centromere file here (.txt, .tsv or .csv, unzipped), or ",
                            Input(type="file", name="annotation_file", id="annotation-file", accept=".txt,.tsv,.csv"),
                            # Empties the chosen cytoband/centromere file and its box (input.js)
                            Button("Clear", type="button", id="clear-annotation", cls="secondary outline clear-button"),
                            id="annotation-drop"),
                        # Red line shown by input.js when the box holds the other kind of file than the one chosen
                        P(id="annotation-warning", cls="type-warning", role="alert", hidden=True),
                        # Shows the chosen cytoband/centromere file (input.js), or takes its pasted contents.
                        Textarea(name="annotation_text", id="annotation-text", rows=6,
                                 placeholder="...or paste the cytoband or centromere file contents here"),
                        Small("These files can be downloaded from the UCSC Genome Browser's ",
                              A("Table Browser", href="https://genome.ucsc.edu/cgi-bin/hgTables", target="_blank",
                                rel="noopener"), "."),
                        id="annotation", hidden=True,
                    ),
                ),
                # Buttons for the whole form, set apart from "Choose Genome Build" by a divider line (style.css
                # .submit-area), so they read as part of the page rather than of the genome section.
                Div(
                    # Greyed out by input.js until data, a file type and a genome (and, for User-defined, the kind
                    # and file) are given; the line under it says what is still missing. Without JavaScript it stays
                    # clickable and /run reports what is missing.
                    Button("Submit", type="submit", id="draw"),
                    # Empties every file and text box and the results below (input.js); the choices stay as they are.
                    Button("Clear all fields", type="button", id="clear-all", cls="secondary outline"),
                    P(id="draw-hint"),
                    Span("Drawing karyograms...", id="busy", cls="htmx-indicator", aria_busy="true"),
                    cls="submit-area"),
            ),
            Div(id="result"),
            id="input",
        ),
        # RadiKaryo version, just above the footer's divider line (left out if the executable could not be asked)
        *([P(f"RadiKaryo version {RADIKARYO_VERSION}", cls="version-line")] if RADIKARYO_VERSION else []),
        site_footer(),
        # Results overlay: two tabs, the karyogram viewer (in a frame) and the summary file (as text). input.js fills
        # and opens it after a run, and switches tabs.
        Dialog(
            Div(Div(Button("Karyograms", type="button", cls="overlay-tab", data_tab="viewer"),
                    Button("Summary", type="button", cls="overlay-tab", data_tab="summary"),
                    cls="overlay-tabs", role="tablist"),
                Div(A("Download summary file", id="summary-download", href="#", hidden=True),
                    A("Open in new tab", id="viewer-newtab", href="#", target="_blank", rel="noopener"),
                    Button("\u00d7", type="button", id="viewer-close", aria_label="Close results", cls="secondary"),
                    cls="viewer-tools"),
                cls="viewer-bar"),
            Iframe(id="viewer-frame", title="Karyogram viewer"),
            Pre(id="summary-text", hidden=True),
            id="viewer-overlay",
        ),
        Script(src=f"/input.js?v={static_version('input.js')}"),
        cls="container",
    )


def site_footer():
    """Builds the bottom of the page as four spaced sections: GitHub link (with its logo); authors and date of the
    last website update; funder logos; the logo of the host of the website. Changes nothing."""
    credits = [f"Authors: {AUTHOR}, ", A(LAB_NAME, href=LAB_URL, target="_blank", rel="noopener"), Br(),
               f"Last updated {LAST_UPDATED}"]
    return Footer(
        Div(A(Img(src=f"/{GITHUB_ICON_FILE}", alt="", width="24", height="24"), "GitHub",
              href=GITHUB_URL, target="_blank", rel="noopener", cls="github-link"),
            cls="footer-links"),
        P(*credits, cls="byline"),
        Div(
            Small("Funded by"),
            Div(*[Img(src=f"/funders/{file}", alt=name, title=name, height="50") for file, name in FUNDERS],
                cls="funder-logos"),
            cls="funders",
        ),
        Div(
            Small("Hosted by"),
            Img(src=f"/{HOST[0]}", alt=HOST[1], title=HOST[1], height="50"),
            cls="funders host",
        ),
        cls="site-footer",
    )

# ------------------------------------------
# Search engines: robots.txt, sitemap.xml and Google's site verification file
# ------------------------------------------
# robots.txt and sitemap.xml are in static/; the paths come from BASE_DIR, so they work whatever folder the site is
# started from. Google's verification file is in templates/, outside static/.
TEMPLATES_DIR = BASE_DIR / "templates"
GOOGLE_VERIFICATION_FILE = "google073cde33dc21f776.html"


@rt('/robots.txt')
def robots():
    """Sends static/robots.txt, which tells search engine crawlers what they may visit. Changes nothing."""
    return FileResponse(BASE_DIR / "static" / "robots.txt", media_type="text/plain")


@rt('/sitemap.xml')
def sitemap():
    """Sends static/sitemap.xml, the list of the site's pages for search engines. Changes nothing."""
    return FileResponse(BASE_DIR / "static" / "sitemap.xml", media_type="application/xml")


@rt(f"/{GOOGLE_VERIFICATION_FILE}")
def google_verification():
    """Sends Google Search Console's verification file, which proves the site belongs to its owner. Changes nothing."""
    return FileResponse(TEMPLATES_DIR / GOOGLE_VERIFICATION_FILE, media_type="text/html")


# FastHTML's route for files in static/ (any address ending in .html, .txt, ...) was added first and would answer
# these addresses with "not found"; moving their routes to the front of the list makes them answer first.
for path in ("/robots.txt", "/sitemap.xml", f"/{GOOGLE_VERIFICATION_FILE}"):
    route = next(r for r in app.router.routes if getattr(r, "path", None) == path)
    app.router.routes.remove(route)
    app.router.routes.insert(0, route)


# ------------------------------------------
# Running radikaryo
# ------------------------------------------
@rt('/run', methods=['POST'])
async def run(req):
    """Runs radikaryo on the uploaded or pasted data and returns the result box shown under the form."""
    if not csrf_ok(req):
        return error_box("This page has expired. Please reload it (F5) and try again.")

    if int(req.headers.get("content-length", "0")) > MAX_INPUT_BYTES:
        return error_box(f"The data is larger than the {MAX_INPUT_MB} MB limit of this website. "
                         "Use the radikaryo program on your own computer for files this big.")

    form = await req.form(max_part_size=MAX_INPUT_BYTES)       # The default limit for the paste box is only 1 MB
    input_file_type = form.get("input_file_type")
    genome = form.get("genome")
    demo = form.get("demo")

    # Nothing is guessed from the data: the visitor picks the file type and the genome.
    if input_file_type not in ("sdd", "sdr"):
        return error_box("Please choose SDD or SDR under \"Input SDD or SDR files\".")
    if genome not in GENOMES:
        return error_box("Please choose a genome under \"Choose Genome Build\".")

    # User-defined genome: one cytoband or centromere file, of the kind the visitor says it is.
    annotation_kind, annotation_name, annotation_data = None, None, b""
    if genome == "user":
        annotation_kind = form.get("annotation_kind")
        if annotation_kind not in ("cytoband", "centromere"):
            return error_box("Please choose whether your file is a cytoband file or a centromere file "
                             "under \"Choose Genome Build\".")
        annotation_upload = form.get("annotation_file")
        if annotation_upload is not None and getattr(annotation_upload, "filename", ""):
            # Its extension is kept, so RadiKaryo's messages name the file as the visitor knows it (e.g. "cytoBand.txt").
            suffix = re.sub(r"[^A-Za-z0-9.]", "", Path(annotation_upload.filename).suffix)[:10]
            annotation_name = safe_filename(annotation_upload.filename, default=annotation_kind) + suffix
            annotation_data = await annotation_upload.read()
        else:                                                   # No file: its contents pasted into the panel's box
            annotation_name = f"{annotation_kind}.txt"
            annotation_data = form.get("annotation_text", "").encode("utf-8")
        if not annotation_data.strip():
            return error_box(f"No {annotation_kind} file given. Choose or paste one under \"Choose Genome Build\".")
        if len(annotation_data) > MAX_ANNOTATION_BYTES:
            return error_box(f"The {annotation_kind} file is larger than {MAX_ANNOTATION_MB} MB. "
                             "Cytoband and centromere files are usually well under 1 MB: check that it is the right file.")

    upload = form.get("file_data")
    if upload is not None and getattr(upload, "filename", ""):  # An uploaded file wins over the text box
        name = safe_filename(upload.filename, default="uploaded")
        data = await upload.read()
    else:
        # Text in the paste box: typed or pasted by the visitor, or put there by a demo button (then named after
        # that example file, e.g. "exampleSDD").
        name = DEMOS[demo].stem if demo in DEMOS else "pasted"
        data = form.get("data_text", "").encode("utf-8")

    if not data.strip():
        return error_box("No data given. Choose a file or paste SDD/SDR data into the box under \"Input SDD or SDR files\".")

    if job_slots.locked():                                      # Safeguard: a few big files at once could exhaust the server
        return error_box("The server is busy drawing other karyograms. Please try again in a minute.")

    async with job_slots:
        job_id, folder = prepare_temp_folder()
        file_path = folder / f"{name}.txt"
        file_path.write_bytes(data.replace(b"\r\n", b"\n"))       # Pasted text from Windows browsers uses CRLF
        annotation_path = None
        if annotation_data:
            # Its own subfolder, so its name can never clash with the SDD/SDR file or radikaryo's outputs.
            # Written as given (radikaryo reads CRLF, a BOM and gzip-detection itself).
            (folder / "genome").mkdir()
            annotation_path = folder / "genome" / annotation_name
            annotation_path.write_bytes(annotation_data)
        # radikaryo runs in a separate thread, so the site keeps answering other visitors while it draws.
        success, messages = await asyncio.to_thread(run_radikaryo, file_path=file_path, input_file_type=input_file_type,
                                                    user_folder=folder, genome=genome,
                                                    annotation_kind=annotation_kind, annotation_path=annotation_path)

    if not success:
        return error_box("RadiKaryo could not process this data. Its messages are below.", messages)

    found_html, html_error = get_html_file(folder)
    if not found_html:
        return error_box(f"RadiKaryo finished but the karyogram viewer is missing ({html_error}), "
                         "for example because no cell has data.")
    found_summary, _ = get_summary(folder)

    return Article(
        Header(Strong("Karyograms ready")),
        # RadiKaryo's warnings, above the buttons so they are read first, e.g. chromosome sizes that differ from the
        # cytoband file's by more than 1%. The box is only there when RadiKaryo gave warnings.
        Div(Pre(messages), cls="notes") if messages else "",
        Div(
            # input.js opens the results overlay on top of this page, with a "Karyograms" tab (the viewer) and a
            # "Summary" tab (the summary file); without JavaScript the link opens the viewer in a new tab.
            A("Open karyogram viewer", href=f"/jobs/{job_id}/viewer", target="_blank", role="button",
              cls="open-results", data_viewer=f"/jobs/{job_id}/viewer",
              data_summary=f"/jobs/{job_id}/summary" if found_summary else ""),
            A("Download summary file", href=f"/jobs/{job_id}/summary", role="button", cls="secondary outline")
            if found_summary else "",
            cls="actions",
        ),
        Footer(Small(f"The viewer opens on top of this page, with the summary in its second tab, and has its own "
                     f"PNG/SVG downloads. These results are deleted from the server after {KEEP_MINUTES} minutes.")),
    )


# ------------------------------------------
# Results of a run
# ------------------------------------------
@rt('/demo/{kind}', methods=['GET'])
def demo_file(kind: str):
    """Sends the text of the demo SDD or SDR example file, so input.js can show it in the paste box when a demo button
    is clicked. Only the two files in DEMOS can be read this way. Changes nothing."""
    if kind not in DEMOS or not DEMOS[kind].is_file():
        return PlainTextResponse("Demo file not found.", status_code=404)
    return PlainTextResponse(DEMOS[kind].read_text(encoding="utf-8", errors="replace"))


@rt('/jobs/{job_id}/viewer', methods=['GET'])
def viewer(job_id: str):
    folder = get_user_folder(job_id)
    found, viewer_path = get_html_file(folder) if folder else (False, None)
    if not found:
        return expired_page()
    return FileResponse(viewer_path, media_type="text/html")


@rt('/jobs/{job_id}/summary', methods=['GET'])
def summary(job_id: str, req):
    folder = get_user_folder(job_id)
    found, summary_path = get_summary(folder) if folder else (False, None)
    if not found:
        return expired_page()
    # ?view=1: shown in the overlay's Summary tab (or a new tab) instead of downloaded.
    if req.query_params.get("view"):
        return FileResponse(summary_path, media_type="text/plain; charset=utf-8")
    return FileResponse(summary_path, media_type="text/plain", filename=summary_path.name)


# ------------------------------------------
# Messages
# ------------------------------------------
def error_box(message, details=""):
    # Status 200 on purpose: htmx only shows answers with a success status.
    return Article(
        Header(Strong("Could not draw the karyograms"), cls="error"),
        P(message),
        Pre(details) if details else "",
    )


def expired_page():
    return Titled("Results no longer available",
                  P(f"Results are kept for {KEEP_MINUTES} minutes. Please run your data again."),
                  A("Back to RadiKaryo", href="/", role="button"))


# ------------------------------------------
# Starting the site: `python main.py`
# ------------------------------------------
def run_production():
    """gunicorn with uvicorn workers on a unix socket; nginx passes visitors to that socket.
    The same as `gunicorn -k uvicorn_worker.UvicornWorker --bind unix:SOCKET_PATH ... main:app`, with the
    settings kept here and in .env instead of in the systemd file."""
    from gunicorn.app.base import BaseApplication

    options = {
        "bind": f"unix:{SOCKET_PATH}",
        "workers": WORKERS,
        "worker_class": "uvicorn_worker.UvicornWorker",
        "timeout": TIMEOUT_SECONDS + 30,     # A bit above radikaryo's own limit, so its timeout message reaches the user
        "umask": 0o007,                      # Socket readable/writable by its owner and group (www-data, so nginx)
        "accesslog": "-",                    # Requests and errors go to the service log (journalctl -u radikaryo-web)
        "errorlog": "-",
        "control_socket_disable": True,      # gunicorn 26+ would otherwise make a control socket in the user's home
    }

    class Server(BaseApplication):
        def load_config(self):
            for key, value in options.items():
                if key in self.cfg.settings:     # Skips settings an older gunicorn does not have
                    self.cfg.set(key, value)

        def load(self):
            return app

    Server().run()


if __name__ == "__main__":
    if DEVELOPMENT:
        serve(port=PORT, host="127.0.0.1")   # Test server on http://localhost:PORT, restarts when a file changes
    else:
        run_production()
