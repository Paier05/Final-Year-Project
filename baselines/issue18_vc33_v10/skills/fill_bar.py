def fill_bar(g=None):
    """Click the 'add' maroon button at (33,61) up to 6 times to fill the progress bar.

    This skill assumes the goal is to fill row 0 with yellow and that clicking
    (33,61) adds yellow cells. It performs up to 6 clicks in one turn to maximize
    progress. It stops early if the bar is full or if the game ends.
    Returns the number of clicks performed.
    """
    g = grid() if g is None else np.asarray(g)
    clicks = 0
    for _ in range(6):
        # Check if the button is still maroon (colour 9)
        if g.shape[0] > 33 and g.shape[1] > 61 and g[33, 61] == 9:
            result = action(6, x=61, y=33)
            clicks += 1
            g = grid()
            # Stop if the progress bar is full (all yellow in row 0)
            if np.sum(g[0] == 4) == 64:
                break
            # Stop if game over
            if result.get('game_over', False):
                break
        else:
            break
    return clicks
