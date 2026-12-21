#!/usr/bin/env python3
"""Draw an article hero card (same look as the product cards) for an auto-written guide.

  python3 scripts/make-guide-card.py <out.jpg> "<title>" <category> "<subcategory words>"

category is one of the product categories (hair-tools, tools, cleansers, ...), which picks the pill label and the
container shape. Only illustration: no Amazon photos are used (see make-product-cards.py).
"""
import importlib.util, os, sys
here = os.path.dirname(os.path.abspath(__file__))
spec = importlib.util.spec_from_file_location('mpc', os.path.join(here, 'make-product-cards.py'))
mpc = importlib.util.module_from_spec(spec); spec.loader.exec_module(mpc)
out, title, category, sub = sys.argv[1:5]
mpc.card({'brand': 'OraeSkin Guide', 'name': title, 'category': category, 'subcategory': sub}).save(out, 'JPEG', quality=88, optimize=True)
print('wrote', out)
