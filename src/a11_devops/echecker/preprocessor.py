"""Inputs to C dependency observation shared by the supported project profiles."""


def preprocessor_lines(text):
    """Keep directive lines, including the physical lines they continue onto."""
    selected = []
    continued = False
    for line in text.splitlines():
        if continued or line.lstrip().startswith("#"):
            selected.append(line)
            continued = line.rstrip().endswith("\\")
    return selected
