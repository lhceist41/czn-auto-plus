"""Remove the modes' Configuration row.

Upstream's modes show a row of buttons that import, export, save and swap configs. This fork does not offer the row.
"""

from ok import Logger

logger = Logger.get_logger(__name__)

# The Configuration row, declared by Chaos and Sortie. A saved config holding this key loses it the next time it loads.
ROW_KEY = "配置操作"

_patched = False


def remove_config_row(task):
    """Take the Configuration row out of a mode's settings.

    Args:
        task: The task whose settings are being built, before its saved config is read.
    """
    task.default_config.pop(ROW_KEY, None)
    task.config_type.pop(ROW_KEY, None)


def apply():
    """Remove the Configuration row as each task is set up."""
    global _patched
    if _patched:
        return
    try:
        from ok.task.task import BaseTask
    except ImportError:
        logger.warning("could not import BaseTask, the Configuration row is left as upstream has it")
        return

    original_load_config = BaseTask.load_config

    def patched_load_config(self):
        # By now the task is fully built, so its settings are there to edit. They are not while this module is being read.
        try:
            remove_config_row(self)
        except Exception as error:
            logger.warning(f"could not remove the Configuration row for {self.__class__.__name__}: {error}")
        original_load_config(self)

    BaseTask.load_config = patched_load_config
    _patched = True
