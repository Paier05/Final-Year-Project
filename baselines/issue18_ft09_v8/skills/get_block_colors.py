def get_block_colors(grid_region):
    """Extract the 9 block colors from a 22x22 region (3x3 of 6x6 blocks + gaps)"""
    blocks = []
    for r in [0, 8, 16]:
        for c in [0, 8, 16]:
            block = grid_region[r:r + 6, c:c + 6]
            colors = {}
            for row in block:
                for cell in row:
                    colors[cell] = colors.get(cell, 0) + 1
            if 5 in colors:
                del colors[5]
            if colors:
                dominant = max(colors, key=colors.get)
                blocks.append(dominant)
            else:
                blocks.append(5)
    return blocks
