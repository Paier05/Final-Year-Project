def find_interactive_blocks(g=None):
    """Identify 6x6 blocks in the bottom-right 3x3 grid area that are likely interactive.

    Returns a list of dicts with 'row', 'col' (top-left corner), 'colour', and 'colour_name'.
    """
    g = grid() if g is None else np.asarray(g)
    blocks = []
    # The 3x3 grid of 6x6 blocks is at rows 36-57, cols 36-57
    # Block top-left corners are at rows 36, 44, 52 and cols 36, 44, 52
    for r in [36, 44, 52]:
        for c in [36, 44, 52]:
            # Check the center of the 6x6 block
            center_r, center_c = r + 2, c + 2
            colour = int(g[center_r, center_c])
            if colour not in [0, 4]:  # Exclude black and yellow (background/structure)
                blocks.append({
                    "row": r,
                    "col": c,
                    "colour": colour,
                    "colour_name": COLOURS.get(colour, "unknown")
                })
    return blocks
