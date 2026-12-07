import 'package:material_ui/material_ui.dart';

import 'pages.dart';
import 'village_picker.dart';
import 'service.dart';
import 'settings.dart';

class FarmerPage extends StatefulWidget {
  const FarmerPage({super.key});
  @override
  State<FarmerPage> createState() => _FarmerPageState();
}

class _FarmerPageState extends State<FarmerPage> {
  final quantity = TextEditingController();
  final trip = TextEditingController();
  String crop = 'Tomato';
  String unit = 'kg';
  late Future<Feed> catalog;
  Uri? origin;
  Json? village, comparison;
  String? message;
  bool comparing = false;
  @override
  void didChangeDependencies() {
    super.didChangeDependencies();
    final s = Scope.of(context);
    if (origin != s.api.origin) {
      origin = s.api.origin;
      catalog = loadFeed(s.api, s.phone, 'sell/crops', {}, cache: true);
    }
  }

  @override
  void dispose() {
    quantity.dispose();
    trip.dispose();
    super.dispose();
  }

  Future<void> compare() async {
    final s = Scope.of(context);
    final q = double.tryParse(quantity.text.trim());
    final cost = double.tryParse(trip.text.trim());
    if (village == null ||
        q == null ||
        !q.isFinite ||
        q <= 0 ||
        (trip.text.trim().isNotEmpty &&
            (cost == null || !cost.isFinite || cost < 0))) {
      setState(
        () => message = s.tr(
          'ಊರು ಆಯ್ಕೆ ಮಾಡಿ. ಪ್ರಮಾಣ ಮತ್ತು ವೆಚ್ಚ ಪರಿಶೀಲಿಸಿ.',
          'Select a village, enter a positive quantity and check the optional cost.',
        ),
      );
      return;
    }
    setState(() {
      comparing = true;
      comparison = null;
      message = null;
    });
    try {
      final result = await s.api.post('sell/compare', {
        'crop': crop,
        'village_id': village!['village_id'],
        'quantity': q,
        'unit': unit,
        'extra_cost': cost,
      });
      if (mounted) setState(() => comparison = result);
    } catch (_) {
      if (mounted) {
        setState(
          () => message = s.tr(
            'ಹೋಲಿಕೆ ಸಿಗಲಿಲ್ಲ. ವಿವರ ಮತ್ತು ಸಂಪರ್ಕ ಪರಿಶೀಲಿಸಿ.',
            'Comparison unavailable. Check your entries and connection.',
          ),
        );
      }
    } finally {
      if (mounted) setState(() => comparing = false);
    }
  }

  void resetOutput() => setState(() {
    comparison = null;
    message = null;
  });
  @override
  Widget build(BuildContext context) {
    final s = Scope.of(context);
    final out = comparison;
    return ListView(
      padding: const EdgeInsets.all(16),
      children: [
        FutureBuilder<Feed>(
          future: catalog,
          builder: (_, snap) {
            final choices = cropChoices(snap.data?.body ?? {}, s);
            if (choices.isEmpty) {
              return Text(
                '${s.tr('ಬೆಳೆ', 'Crop')} · ${s.tr('ಟೊಮಾಟೊ', 'Tomato')}',
              );
            }
            return DropdownButtonFormField<String>(
              initialValue: crop,
              isExpanded: true,
              decoration: InputDecoration(labelText: s.tr('ಬೆಳೆ', 'Crop')),
              items: [
                for (final c in choices)
                  DropdownMenuItem(value: c.key, child: Text(c.label)),
              ],
              onChanged: comparing
                  ? null
                  : (v) {
                      if (v != null) {
                        setState(() {
                          crop = v;
                          comparison = null;
                        });
                      }
                    },
            );
          },
        ),
        const SizedBox(height: 14),
        TextField(
          controller: quantity,
          enabled: !comparing,
          onChanged: (_) => resetOutput(),
          keyboardType: const TextInputType.numberWithOptions(decimal: true),
          decoration: InputDecoration(labelText: s.tr('ಪ್ರಮಾಣ', 'Quantity')),
        ),
        const SizedBox(height: 8),
        SegmentedButton<String>(
          segments: [
            ButtonSegment(value: 'kg', label: Text(s.tr('ಕೆಜಿ', 'kg'))),
            ButtonSegment(
              value: 'quintal',
              label: Text(s.tr('ಕ್ವಿಂಟಲ್', 'quintal')),
            ),
          ],
          selected: {unit},
          onSelectionChanged: comparing
              ? null
              : (v) => setState(() {
                  unit = v.first;
                  comparison = null;
                }),
        ),
        const SizedBox(height: 14),
        OutlinedButton.icon(
          onPressed: comparing
              ? null
              : () async {
                  final value = await chooseVillage(context);
                  if (mounted && value != null) {
                    setState(() {
                      village = value;
                      comparison = null;
                      message = null;
                    });
                  }
                },
          icon: const Icon(Icons.place_outlined),
          label: Text(
            village == null
                ? s.tr('ಊರು ಆಯ್ಕೆ ಮಾಡಿ', 'Choose village')
                : '${(s.kannada ? village!['name_kn'] : null) ?? village!['name']}',
          ),
        ),
        const SizedBox(height: 14),
        TextField(
          controller: trip,
          enabled: !comparing,
          onChanged: (_) => resetOutput(),
          keyboardType: const TextInputType.numberWithOptions(decimal: true),
          decoration: InputDecoration(
            labelText: s.tr(
              'ಒಟ್ಟು ವೆಚ್ಚ ₹ (ಐಚ್ಛಿಕ)',
              'Total trip cost ₹ (optional)',
            ),
          ),
        ),
        const SizedBox(height: 12),
        FilledButton(
          onPressed: comparing ? null : compare,
          child: Text(s.tr('ಮಂಡಿಗಳನ್ನು ಹೋಲಿಸಿ', 'Compare markets')),
        ),
        if (comparing) const LinearProgressIndicator(),
        if (message != null)
          Padding(padding: const EdgeInsets.all(8), child: Text(message!)),
        if (out != null) ...[
          if (records(out['options']).isEmpty)
            Text(
              s.tr(
                'ಹೋಲಿಸಲು ಇತ್ತೀಚಿನ ಸಮಾನ ದರಗಳು ಸಿಗಲಿಲ್ಲ.',
                'No recent comparable quotes for this selection.',
              ),
            ),
          for (final opt in records(out['options']))
            InfoCard(
              title: '${(s.kannada ? opt['mandi_kn'] : null) ?? opt['mandi']}',
              children: [
                Text(
                  '${opt['price_date']} · ${opt['road_km']} km · ${opt['source'] == 'S21' ? 'KMV' : 'Agmarknet'}',
                ),
                Text(
                  [
                    opt['variety'],
                    opt['grade'],
                  ].whereType<String>().join(' · '),
                ),
                if (opt['irregular'] == true)
                  Text(
                    s.tr(
                      'ಈ ಮಂಡಿಯ ವರದಿ ಅನಿಯಮಿತ. ಹೋಗುವ ಮುನ್ನ ವಿಚಾರಿಸಿ.',
                      'This market reports irregularly. Confirm the price before travelling.',
                    ),
                  ),
                Text(
                  '${s.tr('ಸಾಮಾನ್ಯ ಬೆಲೆ', 'Modal price')} · ₹${opt['modal_price']} / ${s.tr('ಕ್ವಿಂಟಲ್', 'quintal')}',
                ),
                Text(
                  '${s.tr('ವೆಚ್ಚದ ಮೊದಲು', 'Before costs')} · ₹${opt['gross_total']}',
                ),
                if (opt['in_hand_total'] != null)
                  Text(
                    '${s.tr('ನೀವು ನಮೂದಿಸಿದ ವೆಚ್ಚದ ನಂತರ', 'After your entered costs')} · ₹${opt['in_hand_total']}',
                  ),
              ],
            ),
        ],
      ],
    );
  }
}
