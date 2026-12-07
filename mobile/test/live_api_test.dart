import 'package:flutter_test/flutter_test.dart';
import 'package:maaru_mitra/service.dart';

void main() {
  const address = String.fromEnvironment('MAARU_TEST_SERVER');
  test(
    'Android client reads the live backend and submits a market comparison',
    () async {
      final api = Api(serverOrigin(address));
      expect(records((await api.get('sell/crops'))['main']), isNotEmpty);
      final villages = records(
        (await api.get('map/villages', {'q': 'Kolar'}))['villages'],
      );
      final village = villages.firstWhere((v) => v['name'] == 'Kolar');
      final sell = await api.post('sell/compare', {
        'crop': 'Tomato',
        'quantity': 1,
        'unit': 'quintal',
        'village_id': village['village_id'],
      });
      expect(sell['quantity_q'], 1);
      expect(records(sell['options']), isNotEmpty);
      expect(
        records(
          (await api.get('prices/compare', {'commodity': 'Tomato'}))['rows'],
        ),
        isNotEmpty,
      );
      final crops = records((await api.get('storage/crops'))['crops']);
      final key =
          crops.firstWhere((c) => c['available'] == true)['key'] as String;
      for (final lang in ['en', 'kn']) {
        final plain = await api.get('storage/plain', {
          'crop': key,
          'lang': lang,
        });
        expect(plain['headline'], isNotEmpty);
        expect(plain['base_week'], isNotEmpty);
      }
      final brief = await api.get('farm-brief', {
        'crop': 'Tomato',
        'village_id': village['village_id'],
      });
      expect(brief['as_of'], isNotEmpty);
      for (final item in records(brief['items'])) {
        expect(item['summary']['en'], isNotEmpty);
        expect(item['summary']['kn'], isNotEmpty);
      }
      expect(records((await api.get('schemes'))['schemes']), isNotEmpty);
      expect(
        (await api.get('evidence/summary'))['data']['clean_price_rows'],
        greaterThan(0),
      );
    },
    skip: address.isEmpty
        ? 'Set MAARU_TEST_SERVER to run against a populated backend.'
        : false,
    timeout: const Timeout(Duration(minutes: 4)),
  );
}
