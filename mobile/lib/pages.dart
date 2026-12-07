import 'package:material_ui/material_ui.dart';

import 'main.dart' show Section;
import 'service.dart';
import 'settings.dart';
import 'village_picker.dart';

typedef Choice = ({String key, String label});
List<Choice> cropChoices(Json data, Settings s, {bool storage = false}) {
  final crops = storage
      ? records(data['crops']).where((c) => c['available'] == true)
      : [
          ...records(data['main']),
          for (final g in records(data['more'])) ...records(g['crops']),
        ];
  final seen = <String>{};
  return [
    for (final c in crops)
      if (c[storage ? 'key' : 'name'] case final String key when seen.add(key))
        (key: key, label: s.kannada ? c['kn'] as String? ?? key : key),
  ];
}

class FeedPage extends StatefulWidget {
  const FeedPage({super.key, required this.section});
  final Section section;
  @override
  State<FeedPage> createState() => _FeedPageState();
}

class _FeedPageState extends State<FeedPage> {
  late String crop;
  late Future<Feed> content;
  Future<Feed>? catalog;
  late Settings settings;
  String? scopeKey;
  bool offerWebAudio = false;
  Json? village;
  bool get hasCrop =>
      [Section.news, Section.store, Section.prices].contains(widget.section);
  @override
  void initState() {
    super.initState();
    crop = widget.section == Section.store ? 'paddy' : 'Tomato';
  }

  @override
  void didChangeDependencies() {
    super.didChangeDependencies();
    settings = Scope.of(context);
    final key = '${settings.lang}|${settings.api.origin}';
    if (scopeKey != key) {
      scopeKey = key;
      reload();
    }
  }

  void reload() {
    final s = settings;
    if (hasCrop) {
      catalog = loadFeed(
        s.api,
        s.phone,
        widget.section == Section.store ? 'storage/crops' : 'sell/crops',
        {},
        cache: true,
      );
    }
    content = switch (widget.section) {
      Section.prices => loadFeed(s.api, s.phone, 'prices/compare', {
        'commodity': crop,
      }, cache: true),
      Section.store => loadFeed(s.api, s.phone, 'storage/plain', {
        'crop': crop,
        'lang': s.lang,
      }),
      Section.news => loadFeed(s.api, s.phone, 'farm-brief', {
        'crop': crop,
        if (village != null) 'village_id': village!['village_id'],
      }, cache: village == null),
      Section.schemes => loadFeed(s.api, s.phone, 'schemes', {}),
      Section.evidence => loadFeed(s.api, s.phone, 'evidence/summary', {}),
      Section.farmer => throw StateError('Farmer has its own form'),
    };
  }

  @override
  void dispose() {
    if (widget.section == Section.news) settings.phone.stop();
    super.dispose();
  }

  Future<void> readBrief(Feed feed, String lang) async {
    final items = visibleBriefItems(feed.body, indiaDay(DateTime.now()));
    final lines = [
      if (feed.saved) lang == 'kn' ? 'ಉಳಿಸಿದ ಪ್ರತಿ' : 'Saved copy',
      '${feed.body['as_of'] ?? ''}',
      for (final item in items) ...[
        '${item['title']?[lang] ?? ''}',
        if (item['status'] == 'stale')
          lang == 'kn' ? 'ಹಳೆಯ ವರದಿ' : 'Older report',
        if (item['date'] != null) '${item['date']}',
        '${item['summary']?[lang] ?? ''}',
        if (item['valid_until'] != null)
          "${lang == 'kn' ? 'ಮಾನ್ಯತೆ' : 'Valid through'} ${item['valid_until']}",
        for (final source in records(item['sources']))
          '${source[lang] ?? source['id']}',
      ],
    ];
    try {
      await settings.phone.speak(lang, lines.join('. '));
    } catch (_) {
      if (mounted) {
        setState(() => offerWebAudio = true);
        notice(
          context,
          settings.tr(
            'ಈ ಭಾಷೆಯ ಧ್ವನಿ ನಿಮ್ಮ ಫೋನಿನಲ್ಲಿ ಲಭ್ಯವಿಲ್ಲ.',
            'This voice is unavailable on your phone.',
          ),
        );
      }
    }
  }

  @override
  Widget build(BuildContext context) {
    final s = settings;
    return ListView(
      padding: const EdgeInsets.all(16),
      children: [
        if (hasCrop)
          FutureBuilder<Feed>(
            future: catalog,
            builder: (ctx, snapshot) {
              final choices = cropChoices(
                snapshot.data?.body ?? {},
                s,
                storage: widget.section == Section.store,
              );
              if (choices.isEmpty) {
                return Text('${s.tr('ಬೆಳೆ', 'Crop')} · $crop');
              }
              return DropdownButtonFormField<String>(
                key: ValueKey(crop),
                initialValue: choices.any((c) => c.key == crop) ? crop : null,
                isExpanded: true,
                decoration: InputDecoration(labelText: s.tr('ಬೆಳೆ', 'Crop')),
                items: [
                  for (final c in choices)
                    DropdownMenuItem(value: c.key, child: Text(c.label)),
                ],
                onChanged: (value) {
                  if (value != null) {
                    setState(() {
                      crop = value;
                      reload();
                    });
                  }
                },
              );
            },
          ),
        if (widget.section == Section.news)
          OutlinedButton.icon(
            onPressed: () async {
              final selected = await chooseVillage(context);
              if (mounted && selected != null) {
                setState(() {
                  village = selected;
                  reload();
                });
              }
            },
            icon: const Icon(Icons.place_outlined),
            label: Text(
              village == null
                  ? s.tr(
                      'ಸ್ಥಳೀಯ ಹವಾಮಾನಕ್ಕೆ ಊರು ಆಯ್ಕೆ ಮಾಡಿ',
                      'Choose village for local weather',
                    )
                  : '${village!['name']}',
            ),
          ),
        if (widget.section == Section.news && village != null)
          TextButton(
            onPressed: () => setState(() {
              village = null;
              reload();
            }),
            child: Text(s.tr('ಊರಿನ ಆಯ್ಕೆ ತೆಗೆದುಹಾಕಿ', 'Clear village')),
          ),
        Align(
          alignment: Alignment.centerRight,
          child: TextButton.icon(
            onPressed: () => setState(reload),
            icon: const Icon(Icons.refresh),
            label: Text(s.tr('ಮತ್ತೆ ಪಡೆಯಿರಿ', 'Refresh')),
          ),
        ),
        FutureBuilder<Feed>(
          future: content,
          builder: (ctx, snap) {
            if (snap.connectionState != ConnectionState.done) {
              return const Center(child: CircularProgressIndicator());
            }
            if (snap.hasError || !snap.hasData) {
              return Text(
                s.tr(
                  'ಮಾಹಿತಿ ಸಿಗಲಿಲ್ಲ. ಸಂಪರ್ಕ ಪರಿಶೀಲಿಸಿ ಮತ್ತೆ ಪ್ರಯತ್ನಿಸಿ.',
                  'Could not load this information. Check Connection on the home screen and try Refresh.',
                ),
              );
            }
            final feed = snap.requireData;
            final body = feed.body;
            final cards = switch (widget.section) {
              Section.prices => priceCards(body),
              Section.store => storeCards(body),
              Section.news => newsCards(feed),
              Section.schemes => schemeCards(body),
              Section.evidence => evidenceCards(body),
              Section.farmer => <Widget>[],
            };
            return Column(
              crossAxisAlignment: CrossAxisAlignment.stretch,
              children: [
                if (feed.saved)
                  Text(
                    s.tr(
                      'ಉಳಿಸಿದ ಪ್ರತಿ · ವರದಿಯ ದಿನಾಂಕ ಪರಿಶೀಲಿಸಿ',
                      'Saved copy · check the report date',
                    ),
                  ),
                if (cards.isEmpty)
                  Text(
                    s.tr(
                      'ಈ ಆಯ್ಕೆಗೆ ಮಾಹಿತಿ ಇಲ್ಲ.',
                      'No reports for this selection.',
                    ),
                  ),
                ...cards,
              ],
            );
          },
        ),
      ],
    );
  }

  List<Widget> priceCards(Json body) {
    final s = settings;
    return [
      for (final row in records(body['rows']))
        InfoCard(
          title: '${(s.kannada ? row['mandi_kn'] : null) ?? row['mandi']}',
          children: [
            for (final key in ['govt', 'kmv'])
              if (row[key] case final Json side)
                Text(
                  '${key == 'govt' ? 'Agmarknet' : 'KMV'} · ${side['date']}\n'
                  '${side['variety']} · ${side['grade']}\n'
                  '${s.tr('ಸಾಮಾನ್ಯ ಬೆಲೆ', 'Modal price')} ₹${side['modal_price']} / ${s.tr('ಕ್ವಿಂಟಲ್', 'quintal')}'
                  '${side['partial_day'] == true ? ' · ${s.tr('ಅಪೂರ್ಣ ದಿನ', 'Partial day')}' : ''}',
                ),
          ],
        ),
    ];
  }

  List<Widget> storeCards(Json body) => [
    InfoCard(
      title: body['headline'] as String,
      children: [
        Text(
          '${settings.tr('ಆಧಾರ ವಾರ', 'Baseline week')} · ${body['base_week']}',
        ),
        for (final line in [
          ...?body['points'],
          body['trust'],
          body['research_note'],
          ...?body['guard_notes'],
        ])
          if (line is String && line.isNotEmpty) Text(line),
      ],
    ),
  ];
  List<Widget> newsCards(Feed feed) {
    final s = settings;
    final items = visibleBriefItems(feed.body, indiaDay(DateTime.now()));
    return [
      Text('${s.tr('ಸುದ್ದಿಯ ದಿನಾಂಕ', 'Brief dated')} · ${feed.body['as_of']}'),
      if (items.isNotEmpty)
        Wrap(
          spacing: 8,
          children: [
            for (final lang in ['kn', 'en'])
              OutlinedButton.icon(
                onPressed: () => readBrief(feed, lang),
                icon: const Icon(Icons.volume_up_outlined),
                label: Text(
                  lang == 'kn' ? 'ಕನ್ನಡದಲ್ಲಿ ಕೇಳಿ' : 'Listen in English',
                ),
              ),
            IconButton(
              tooltip: s.tr('ನಿಲ್ಲಿಸಿ', 'Stop audio'),
              onPressed: s.phone.stop,
              icon: const Icon(Icons.stop),
            ),
          ],
        ),
      if (offerWebAudio)
        OutlinedButton.icon(
          onPressed: () => openLink(context, s.api.origin.resolve('/news')),
          icon: const Icon(Icons.open_in_browser),
          label: Text(
            s.tr(
              'ಕೃಷಿ ಸುದ್ದಿಯನ್ನು ವೆಬ್‌ನಲ್ಲಿ ಕೇಳಿ',
              'Listen on the Farm Brief website',
            ),
          ),
        ),
      if (items.isEmpty)
        Text(
          s.tr(
            'ಈ ಆಯ್ಕೆಗೆ ಪ್ರಸ್ತುತ ಸುದ್ದಿ ಇಲ್ಲ.',
            'No current items for this selection.',
          ),
        ),
      for (final item in items)
        InfoCard(
          title: '${item['title']?[s.lang] ?? ''}',
          children: [
            Text('${item['summary']?[s.lang] ?? ''}'),
            if (item['status'] == 'stale')
              Text(s.tr('ಹಳೆಯ ವರದಿ', 'Older report')),
            if (item['date'] != null)
              Text('${s.tr('ದಿನಾಂಕ', 'Dated')} · ${item['date']}'),
            if (item['valid_until'] != null)
              Text(
                '${s.tr('ಮಾನ್ಯತೆ', 'Valid through')} · ${item['valid_until']}',
              ),
            for (final doc in records(item['documents']))
              if (doc['url'] is String &&
                  RegExp(r'^/api/farm-brief/imd/(en|kn)/[a-f0-9]{64}$')
                      .hasMatch(doc['url']))
                TextButton(
                  onPressed: () =>
                      openLink(context, s.api.origin.resolve(doc['url'])),
                  child: Text(
                    doc['lang'] == 'kn' ? 'ಕನ್ನಡ PDF' : 'English PDF',
                  ),
                ),
            for (final source in records(item['sources']))
              Text('${source[s.lang] ?? source['id']}'),
          ],
        ),
    ];
  }

  List<Widget> schemeCards(Json body) => [
    if (body['checked_at'] != null)
      Text(
        '${settings.tr('ಲಿಂಕ್ ಪರಿಶೀಲಿಸಿದ ದಿನ', 'Links checked')} · ${body['checked_at'].toString().split('T').first}',
      ),
    for (final row in records(body['schemes']))
      InfoCard(
        title: row['name_${settings.lang}'],
        children: [
          Text(row['summary_${settings.lang}']),
          TextButton.icon(
            onPressed: () => openLink(context, Uri.parse(row['url'])),
            icon: const Icon(Icons.open_in_new),
            label: Text(settings.tr('ಅಧಿಕೃತ ಜಾಲತಾಣ', 'Official website')),
          ),
        ],
      ),
  ];
  List<Widget> evidenceCards(Json body) {
    final s = settings;
    final metrics = body['forecast']?['metrics'] as Json? ?? {};
    return [
      InfoCard(
        title: s.tr('ಐತಿಹಾಸಿಕ ಬೆಲೆ ಪರೀಕ್ಷೆ', 'Historical price test'),
        children: [
          if (body['headline']?['period'] case final List period)
            Text(
              "${s.tr('ನಿರ್ಧಾರ ಪರೀಕ್ಷೆಯ ಅವಧಿ', 'Decision test period')} · ${period.join(' → ')}",
            ),
          Text(
            s.tr(
              'ಸಂಶೋಧನೆಯ ಫಲಿತಾಂಶಗಳು. ರೈತನಿಗೆ ಸಿಗುವ ನಿಜವಾದ ಮೊತ್ತ ಬದಲಾಗಬಹುದು.',
              'Research results use recorded market prices. A farmer’s actual proceeds can differ.',
            ),
          ),
          if (body['data']?['date_range'] case final List dates)
            Text(
              "${s.tr('ಬೆಲೆ ದತ್ತಾಂಶದ ಅವಧಿ', 'Price dataset period')} · ${dates.join(' → ')}",
            ),
          if (body['data']?['clean_price_rows'] != null)
            Text(
              '${s.tr('ಬೆಲೆ ದಾಖಲೆಗಳು', 'Price records')} · ${body['data']['clean_price_rows']}',
            ),
        ],
      ),
      for (final entry in metrics.entries)
        InfoCard(
          title:
              '${s.tr('ಟೊಮಾಟೊ', 'Tomato')} · ${entry.key} · ${s.tr('ದಿನಗಳ ಮುನ್ಸೂಚನೆ', 'days ahead')}',
          children: [
            Text(
              '${s.tr('ಸರಾಸರಿ ನಿರಪೇಕ್ಷ ದೋಷ', 'Mean absolute error')} · ₹${entry.value['mae_p50']} / ${s.tr('ಕ್ವಿಂಟಲ್', 'quintal')}',
            ),
            Text(
              '${s.tr('ಬೆಲೆ ಬದಲಾಗದ ಹೋಲಿಕೆಯ ದೋಷ', 'Unchanged-price baseline error')} · ₹${entry.value['mae_persistence']} / ${s.tr('ಕ್ವಿಂಟಲ್', 'quintal')}',
            ),
          ],
        ),
    ];
  }
}

class InfoCard extends StatelessWidget {
  const InfoCard({super.key, required this.title, required this.children});
  final String title;
  final List<Widget> children;
  @override
  Widget build(BuildContext context) => Card(
    child: Padding(
      padding: const EdgeInsets.all(16),
      child: Column(
        crossAxisAlignment: CrossAxisAlignment.start,
        children: [
          Text(title, style: Theme.of(context).textTheme.titleLarge),
          for (final child in children)
            Padding(padding: const EdgeInsets.only(top: 8), child: child),
        ],
      ),
    ),
  );
}
