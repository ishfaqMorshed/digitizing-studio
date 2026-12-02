EDITS = []
E = lambda old, new: EDITS.append((old, new))
E('''PAINT_LINE_MIN = 3.0       # mm, a hairline shorter than this is not stitched
''', '''PAINT_LINE_MIN = 3.0       # mm, a hairline shorter than this is not stitched
PAINT_INK_MIN = 1.0        # mm, a stretch of ink or of gap from this length on is part of the drawing (a stroke or a counter of 4 mm lettering) and is kept as drawn; print speckle is shorter (dots of 0.2 to 0.5 mm on muuu)
''')
E('''    the thread `coarse` has at the same point, outside the tone fields, in connected stretches at least
    PAINT_LINE_MIN long (half their outline). That is ink, not tone: the line between two letters, a stroke
    or a gap of small lettering.''', '''    the thread `coarse` has at the same point, outside the tone fields, in connected stretches at least
    PAINT_INK_MIN long (half their outline). That is ink, not tone: the line between two letters, a stroke
    or a gap of small lettering.''')
E('''    return (np.bincount(cc[rim], minlength=m + 1) / 2.0 >= PAINT_LINE_MIN * PPM)[cc] & lost''', '''    return (np.bincount(cc[rim], minlength=m + 1) / 2.0 >= PAINT_INK_MIN * PPM)[cc] & lost''')
