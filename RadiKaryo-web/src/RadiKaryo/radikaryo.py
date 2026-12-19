import os
import subprocess
from pathlib import Path

from app.config import RADIKARYO_PATH, TIMEOUT_SECONDS


# The website's genome choices and radikaryo's genome option after -k for each ("user" is -u, with the visitor's file)
GENOME_OPTIONS = {"hs1": "--hs1", "hg38": "--hg38", "hg19": "--hg19", "metacentric": "-m"}


def run_radikaryo(file_path: Path, input_file_type: str, user_folder: Path, genome: str = "hs1",
                  annotation_kind: str = None, annotation_path: Path = None):
    """Runs: radikaryo --sdd|--sdr <file_path> -k <genome> <user_folder>, with <genome> one of --hs1, --hg38, --hg19, -m,
    -u --cytoband|--centromere <annotation_path>.
    genome: "hs1" (--hs1, human T2T-CHM13v2.0), "hg38" (--hg38, human GRCh38), "hg19" (--hg19, human GRCh37), "metacentric" (-m)
    or "user" (-u, with annotation_kind "cytoband" or "centromere" and its file).
    radikaryo writes the summary file and the karyogram viewer (in user_folder/temp/) there.
    Returns (success, messages): on failure radikaryo's error messages; on success its warnings, or None."""
    # Argument order is fixed by radikaryo: --sdd|--sdr <file> [-k <genome>] [output directory last].
    command = [str(RADIKARYO_PATH), f"--{input_file_type}", str(file_path), "-k"]
    if genome == "user":
        command += ["-u", f"--{annotation_kind}", str(annotation_path)]
    else:
        command.append(GENOME_OPTIONS[genome])
    command.append(str(user_folder))

    # radikaryo must never open a browser itself: the website shows the viewer. On the server there is no screen, so it
    # never does, but on a desktop it would. On WSL it opens the Windows browser with explorer.exe, which lives in the
    # Windows folders on PATH; a Linux-only PATH hides it, as does removing DISPLAY/WAYLAND_DISPLAY on a Linux desktop.
    # Then local tests behave like the server.
    environment = {key: value for key, value in os.environ.items() if key not in ("DISPLAY", "WAYLAND_DISPLAY")}
    environment["PATH"] = "/usr/local/bin:/usr/bin:/bin"

    try:
        result = subprocess.run(
            command,
            cwd=user_folder,
            env=environment,
            capture_output=True,  # Captures stdout and stderr
            text=True,            # Returns strings instead of bytes
            timeout=TIMEOUT_SECONDS,
        )
    except FileNotFoundError:
        return False, f"RadiKaryo executable not found at {RADIKARYO_PATH}"
    except subprocess.TimeoutExpired:
        return False, (f"Drawing took longer than {TIMEOUT_SECONDS} seconds and was stopped. "
                       "Try fewer cells, or use the radikaryo program on your own computer.")
    except OSError as e:                                    # e.g. the executable is not marked executable (chmod +x)
        return False, f"RadiKaryo could not be started: {e}"

    # radikaryo writes its errors and warnings to stderr (stdout has its banner and progress lines). Server folder
    # names are taken out, e.g. "ERROR: Expected an SDR file, but the file given is an SDD file (sample.txt)."
    messages = result.stderr.replace(f"{user_folder}/genome/", "").replace(f"{user_folder}/", "").strip()

    # The exit code is the reliable signal: 0 means every cell was processed. (Text on stderr alone does not mean
    # failure: warnings, e.g. chromosome sizes differing from the cytoband file's, are shown as notes.)
    if result.returncode != 0:
        return False, messages or f"RadiKaryo stopped with exit code {result.returncode}."

    warnings = "\n".join(line for line in messages.splitlines() if line.startswith("WARNING"))
    return True, warnings or None
