import 'package:material_ui/material_ui.dart';

import 'service.dart';
import 'settings.dart';

Future<Json?> chooseVillage(BuildContext context) =>
    showDialog<Json>(context: context, builder: (_) => const _Picker());

class _Picker extends StatefulWidget {
  const _Picker();
  @override
  State<_Picker> createState() => _PickerState();
}

class _PickerState extends State<_Picker> {
  String query = '';
  Future<Json>? results;
  @override
  Widget build(BuildContext context) {
    final s = Scope.of(context);
    void search() {
      if (query.trim().length >= 2) {
        final request = s.api.get('map/villages', {'q': query.trim()});
        setState(() {
          results = request;
        });
      }
    }

    return AlertDialog(
      scrollable: true,
      title: Text(s.tr('ಊರು ಹುಡುಕಿ', 'Search villages')),
      content: SizedBox(
        width: double.maxFinite,
        child: Column(
          mainAxisSize: MainAxisSize.min,
          children: [
            TextField(
              autofocus: true,
              decoration: InputDecoration(
                labelText: s.tr('ಊರಿನ ಹೆಸರು', 'Village name'),
              ),
              onChanged: (v) => setState(() {
                query = v;
                results = null;
              }),
              onSubmitted: (_) => search(),
            ),
            TextButton.icon(
              icon: const Icon(Icons.search),
              label: Text(s.tr('ಹುಡುಕಿ', 'Search')),
              onPressed: query.trim().length < 2 ? null : search,
            ),
            if (results != null)
              FutureBuilder<Json>(
                future: results,
                builder: (_, snap) {
                  if (snap.connectionState != ConnectionState.done) {
                    return const LinearProgressIndicator();
                  }
                  if (snap.hasError) {
                    return Text(
                      s.tr(
                        'ಹುಡುಕಾಟ ವಿಫಲವಾಗಿದೆ. ಮತ್ತೆ ಪ್ರಯತ್ನಿಸಿ.',
                        'Search failed. Try again.',
                      ),
                    );
                  }
                  final rows = records(snap.data?['villages']);
                  if (rows.isEmpty) {
                    return Text(
                      s.tr('ಹೊಂದುವ ಊರು ಸಿಗಲಿಲ್ಲ.', 'No matching villages.'),
                    );
                  }
                  return Column(
                    children: [
                      for (final v in rows)
                        ListTile(
                          title: Text(
                            '${(s.kannada ? v['name_kn'] : null) ?? v['name']}',
                          ),
                          subtitle: v['kind'] == null
                              ? null
                              : Text('${v['name']} · ${v['kind']}'),
                          onTap: () => Navigator.pop(context, v),
                        ),
                    ],
                  );
                },
              ),
          ],
        ),
      ),
      actions: [
        TextButton(
          onPressed: () => Navigator.pop(context),
          child: Text(s.tr('ಮುಚ್ಚಿ', 'Close')),
        ),
      ],
    );
  }
}
