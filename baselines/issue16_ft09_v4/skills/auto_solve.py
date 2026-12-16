def auto_solve():
    """Automatically click responsive blocks until the level is cleared or game over.

    Clicks the 8 outer blocks in the bottom-right 3x3 grid (rows 36-57, cols 36-57) in a
    round-robin fashion. Stops immediately if `levels_completed` > 0 or `game_over` is True.
    Returns a summary of actions taken and the final state.
    """
    # Responsive block centers (row, col). Center (44,44) is excluded.
    centers = [(39,39), (39,47), (39,55), (47,39), (47,55), (55,39), (55,47), (55,55)]
    i = 0
    actions_taken = 0
    while True:
        r, c = centers[i % len(centers)]
        res = action(6, x=c, y=r)
        actions_taken += 1
        if res.get("levels_completed", 0) > 0 or res.get("game_over", False):
            return {"actions": actions_taken, "result": res, "status": "stopped"}
        # If we run out of actions in the turn, the loop will be interrupted by the sandbox cap,
        # but we check status to be safe if possible (though action() handles the cap).
        # We rely on the sandbox to stop us if we hit the 6-action cap.
        i += 1
        # Safety break to avoid infinite loop if action() doesn't raise on cap (it does, but just in case)
        if actions_taken > 100:
            return {"actions": actions_taken, "result": res, "status": "limit"}
