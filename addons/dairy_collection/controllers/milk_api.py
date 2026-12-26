import hmac
import json
from odoo import http
from odoo.exceptions import UserError, ValidationError
from odoo.http import request


class DairyMilkAPIController(http.Controller):

    def _authenticate(self):
        """Verify X-API-Key header against ir.config_parameter safely."""
        api_key = request.httprequest.headers.get('X-API-Key', '')
        expected_key = request.env['ir.config_parameter'].sudo().search([('key', '=', 'dairy.api_key')], limit=1).value or ''
        if not expected_key or not hmac.compare_digest(api_key, expected_key):
            return False
        return True

    @http.route('/api/v1/dairy/receipts', type='http', auth='public', methods=['GET'], csrf=False)
    def list_receipts(self, **kwargs):
        if not self._authenticate():
            return request.make_json_response({'error': 'Unauthorized: Invalid X-API-Key'}, status=401)

        receipts = request.env['dairy.milk.receipt'].sudo().search([], limit=50)
        data = [
            {
                'id': r.id,
                'reference': r.name,
                'week': r.week_id.name or None,
                'supplier': r.supplier_id.name,
                'date': str(r.date),
                'shift': r.shift,
                'milk_type': r.milk_type,
                'pricing_mode': r.pricing_mode,
                'quantity_kg': r.quantity_kg,
                'cow_separated_kg': r.cow_separated_kg,
                'actual_buffalo_kg': r.actual_buffalo_kg,
                'actual_cow_kg': r.actual_cow_kg,
                'fat_percentage': r.fat_percentage,
                'unit_price': r.unit_price,
                'total_amount': r.total_amount,
                'state': r.state,
            }
            for r in receipts
        ]
        return request.make_json_response({'count': len(data), 'data': data}, status=200)

    @http.route('/api/v1/dairy/receipts', type='http', auth='public', methods=['POST'], csrf=False)
    def create_receipt(self, **kwargs):
        if not self._authenticate():
            return request.make_json_response({'error': 'Unauthorized: Invalid X-API-Key'}, status=401)

        try:
            payload = json.loads(request.httprequest.data.decode('utf-8') or '{}')
        except json.JSONDecodeError:
            return request.make_json_response({'error': 'Invalid JSON payload'}, status=400)

        required = ('supplier_id', 'milk_type', 'quantity_kg')
        missing = [f for f in required if f not in payload]
        if missing:
            return request.make_json_response({'error': f'Missing required fields: {missing}'}, status=400)

        vals = {
            'supplier_id': int(payload['supplier_id']),
            'milk_type': payload['milk_type'],
            'quantity_kg': float(payload['quantity_kg']),
            'cow_separated_kg': float(payload.get('cow_separated_kg', 0.0)),
            'fat_percentage': float(payload.get('fat_percentage', 0.0)),
            'pricing_mode': payload.get('pricing_mode', 'fixed'),
            'shift': payload.get('shift', 'morning'),
        }
        if 'unit_price' in payload:
            vals['unit_price'] = float(payload['unit_price'])
        if 'date' in payload:
            vals['date'] = payload['date']
        if 'week_id' in payload:
            vals['week_id'] = int(payload['week_id'])

        try:
            receipt = request.env['dairy.milk.receipt'].sudo().create(vals)
        except (ValidationError, UserError, ValueError) as exc:
            return request.make_json_response({'error': str(exc)}, status=400)

        return request.make_json_response(
            {
                'id': receipt.id,
                'reference': receipt.name,
                'week': receipt.week_id.name or None,
                'actual_buffalo_kg': receipt.actual_buffalo_kg,
                'actual_cow_kg': receipt.actual_cow_kg,
                'total_amount': receipt.total_amount,
                'state': receipt.state,
            },
            status=201,
        )
