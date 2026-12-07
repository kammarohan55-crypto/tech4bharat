import 'dart:io';

import 'package:flutter_test/flutter_test.dart';
import 'package:material_ui/material_ui.dart';
import 'package:maaru_mitra/main.dart';
import 'package:maaru_mitra/service.dart';
import 'package:maaru_mitra/settings.dart';

class MemoryPhone extends Phone {
  final values = <String, String>{};
  @override
  Future<String?> read(String key) async => values[key];
  @override
  Future<void> save(String key, String value) async {
    values[key] = value;
  }

  @override
  Future<void> stop() async {}
  @override
  Future<void> speak(String lang, String text) async {
    throw StateError('Test phone has no installed voice');
  }
}

class TestApi extends Api {
  TestApi() : super(Uri.parse('https://example.invalid'));
  bool offline = false;
  // Test-only fixtures exercise rendering and network failure.
  @override
  Future<Json> get(String path, [Map<String, String> query = const {}]) async {
    if (offline) throw const SocketException('offline');
    return switch (path) {
      'sell/crops' => {
        'main': [
          {'name': 'Tomato', 'kn': 'ಟೊಮಾಟೊ'},
        ],
        'more': [],
      },
      'farm-brief' => {
        'as_of': '2026-12-01',
        'items': [
          {
            'kind': 'price',
            'status': 'current',
            'title': {'en': 'Market update', 'kn': 'ಮಂಡಿ ಬೆಲೆ'},
            'summary': {'en': 'Test summary', 'kn': 'ಪರೀಕ್ಷೆ'},
          },
        ],
      },
      'storage/crops' => {
        'crops': [
          {'key': 'paddy', 'kn': 'ಭತ್ತ', 'available': true},
        ],
      },
      'storage/plain' => {
        'headline': 'Test outlook',
        'base_week': '2026-11-29',
        'points': [],
        'guard_notes': [],
      },
      'map/villages' => {
        'villages': [
          {'name': 'Test village', 'village_id': 'fixture', 'kind': 'village'},
        ],
      },
      _ => {},
    };
  }

  Json? submitted;
  @override
  Future<Json> post(String path, Json body) async {
    submitted = body;
    return {'options': []};
  }
}

void main() {
  test(
    'server settings accept HTTPS and only the three local HTTP addresses',
    () {
      expect(
        serverOrigin('https://farm.example/').origin,
        'https://farm.example',
      );
      for (final host in ['localhost', '127.0.0.1', '10.0.2.2']) {
        expect(serverOrigin('http://$host:8080').port, 8080);
      }
      for (final input in [
        'http://farm.example',
        'file:///private',
        'https://user@farm.example',
        'https://farm.example/api',
        'https://farm.example?key=x',
        'https://farm.example/#token',
      ]) {
        expect(() => serverOrigin(input), throwsFormatException);
      }
    },
  );

  test('expiry and issue checks use the Indian calendar day', () {
    final today = indiaDay(DateTime.utc(2026, 12, 6, 18, 30));
    expect(today, '2026-12-07');
    final body = {
      'as_of': '2026-12-06',
      'items': [
        {'kind': 'advisory', 'valid_until': '2026-12-06'},
        {'kind': 'advisory', 'date': '2026-12-08', 'valid_until': '2026-12-10'},
        {'kind': 'advisory', 'status': 'current'},
        {'kind': 'advisory', 'date': '2026-12-06', 'valid_until': today},
        {'kind': 'weather', 'status': 'current'},
        {'kind': 'price', 'date': '2026-12-06'},
      ],
    };
    expect(visibleBriefItems(body, today).map((i) => i['kind']), [
      'advisory',
      'price',
    ]);
  });

  test('offline fallback requires a matching server, crop and path', () async {
    final api = TestApi(), phone = MemoryPhone();
    final fresh = await loadFeed(api, phone, 'farm-brief', {
      'crop': 'Tomato',
    }, cache: true);
    expect(fresh.saved, isFalse);
    api.offline = true;
    final saved = await loadFeed(api, phone, 'farm-brief', {
      'crop': 'Tomato',
    }, cache: true);
    expect(saved.saved, isTrue);
    expect(saved.body['as_of'], fresh.body['as_of']);
    await expectLater(
      loadFeed(api, phone, 'farm-brief', {'crop': 'Beans'}, cache: true),
      throwsA(isA<SocketException>()),
    );
    await expectLater(
      loadFeed(api, phone, 'storage/plain', {}),
      throwsA(isA<SocketException>()),
    );
  });

  testWidgets(
    'Kannada home and English Farm Brief fit a narrow phone; language persists',
    (tester) async {
      tester.view.devicePixelRatio = 1;
      tester.view.physicalSize = const Size(320, 680);
      addTearDown(tester.view.resetPhysicalSize);
      addTearDown(tester.view.resetDevicePixelRatio);
      final phone = MemoryPhone();
      await tester.pumpWidget(MaaruApp(settings: Settings(TestApi(), phone)));
      await tester.pumpAndSettle();
      expect(find.text('ಮಾರು ಮಿತ್ರ'), findsOneWidget);
      await tester.tap(find.text('English'));
      await tester.pumpAndSettle();
      expect(phone.values['language'], 'en');
      await tester.tap(find.text('Farm Brief'));
      await tester.pumpAndSettle();
      expect(find.text('Market update'), findsOneWidget);
      expect(find.text('Listen in English'), findsOneWidget);
      expect(find.text('ಕನ್ನಡದಲ್ಲಿ ಕೇಳಿ'), findsOneWidget);
      await tester.tap(find.text('Listen in English'));
      await tester.pumpAndSettle();
      expect(find.text('Listen on the Farm Brief website'), findsOneWidget);
      expect(tester.takeException(), isNull);
    },
  );

  testWidgets(
    'farmer selects a village and submits the confirmed quantity without invented costs',
    (tester) async {
      final api = TestApi();
      await tester.pumpWidget(
        MaaruApp(settings: Settings(api, MemoryPhone(), kannada: false)),
      );
      await tester.pumpAndSettle();
      await tester.tap(find.text('Where to sell'));
      await tester.pumpAndSettle();
      await tester.tap(find.text('Compare markets'));
      await tester.pumpAndSettle();
      expect(api.submitted, isNull);
      await tester.enterText(find.byType(TextField).first, '2');
      await tester.tap(find.text('Choose village'));
      await tester.pumpAndSettle();
      await tester.enterText(
        find.descendant(
          of: find.byType(AlertDialog),
          matching: find.byType(TextField),
        ),
        'Test',
      );
      await tester.pumpAndSettle();
      await tester.tap(find.text('Search'));
      await tester.pumpAndSettle();
      await tester.tap(find.text('Test village').first);
      await tester.pumpAndSettle();
      await tester.tap(find.text('Compare markets'));
      await tester.pumpAndSettle();
      expect(api.submitted, {
        'crop': 'Tomato',
        'village_id': 'fixture',
        'quantity': 2.0,
        'unit': 'kg',
        'extra_cost': null,
      });
      expect(
        find.text('No recent comparable quotes for this selection.'),
        findsOneWidget,
      );
    },
  );
}
