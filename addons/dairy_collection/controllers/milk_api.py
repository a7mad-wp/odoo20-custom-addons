import hmac
import json
from odoo import http
from odoo.exceptions import ValidationError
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
                'supplier': r.supplier_id.name,
                'date': str(r.date),
                'milk_type': r.milk_type,
                'quantity_kg': r.quantity_kg,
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

        required = ('supplier_id', 'milk_type', 'quantity_kg', 'unit_price')
        missing = [f for f in required if f not in payload]
        if missing:
            return request.make_json_response({'error': f'Missing required fields: {missing}'}, status=400)

        try:
            receipt = request.env['dairy.milk.receipt'].sudo().create({
                'supplier_id': int(payload['supplier_id']),
                'milk_type': payload['milk_type'],
                'quantity_kg': float(payload['quantity_kg']),
                'unit_price': float(payload['unit_price']),
                'fat_percentage': float(payload.get('fat_percentage', 0.0)),
                'shift': payload.get('shift', 'morning'),
            })
        except (ValidationError, ValueError) as exc:
            return request.make_json_response({'error': str(exc)}, status=400)

        return request.make_json_response(
            {
                'id': receipt.id,
                'reference': receipt.name,
                'total_amount': receipt.total_amount,
                'state': receipt.state,
            },
            status=201,
        )
