"""Quick validation for performance page sales additions."""
import ast, sys
sys.path.insert(0, '.')

ast.parse(open('src/analytics/kdp_scraper.py').read())
ast.parse(open('src/dashboard/app.py').read())
print('Python syntax OK')

from src.dashboard.app import app, _get_performance_data
with app.test_request_context('/performance'):
    from flask import render_template
    books = _get_performance_data()
    assert books, "No books returned"
    b = books[0]
    for f in ('units_30d', 'royalty_30d', 'velocity_wk', 'cover_verdict', 'sales_refreshed'):
        assert f in b, f'Missing field on book dict: {f}'
    html = render_template('performance.html', books=books, jobs={})
    for check in ('Refresh Sales', 'coverAnalysis', 'salesBar',
                  'buildCoverAnalysis', 'refreshSales', 'sales_refresh', 'Cover Performance'):
        assert check in html, f'Template missing: {check}'
    print(f'Template OK — {len(books)} books, {len(html):,} chars')
    print('Sample verdicts:', [b["cover_verdict"] for b in books[:5]])
    # Confirm new endpoint is registered
    rules = [str(r) for r in app.url_map.iter_rules()]
    assert any('sales_refresh' in r for r in rules), 'Route /api/performance/sales_refresh not registered'
    print('Route /api/performance/sales_refresh: OK')
    print('ALL CHECKS PASSED')
