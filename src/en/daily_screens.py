"""Read and move between the home screen, Ark City and the dialogs the Daily jobs share.

Upstream starts every mode from inside its own mode's lobby, so nothing in `ok_tasks/` can reach Ark City or get back home from it.
Screens are read here in the English the client draws, not through `ocr.po`, and every position is a screen fraction. The jobs'
setting names live here too, because both the jobs and the settings page import them.
"""

# The jobs' setting names, which are also their Info rows.
GARDEN_CAFE = "Garden Cafe"
CAFE_ORDER = "Cafe Order"
POLICY_OFFICE = "Policy Office"
EXCURSIONS = "Excursions"
# The two ways the Garden Cafe serves its daily order: Aether now, or a bottle to keep.
FOR_HERE, TO_GO = "For Here", "To Go"


class JobFailed(Exception):
    """A Daily job cannot carry on. Its message is the reason shown on the job's Info row."""
