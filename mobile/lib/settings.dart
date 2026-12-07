import 'package:material_ui/material_ui.dart';

import 'service.dart';

class Settings extends ChangeNotifier {
  Settings(this.api, this.phone, {this.kannada = true});
  Api api;
  final Phone phone;
  bool kannada;
  String tr(String kn, String en) => kannada ? kn : en;
  String get lang => kannada ? 'kn' : 'en';
  Future<void> toggle() async {
    kannada = !kannada;
    notifyListeners();
    await phone.save('language', lang);
  }

  Future<void> changeServer(Uri url) async {
    await phone.save('server', url.origin);
    api = Api(url);
    notifyListeners();
  }
}

class Scope extends InheritedNotifier<Settings> {
  const Scope({super.key, required Settings settings, required super.child})
    : super(notifier: settings);
  static Settings of(BuildContext context) =>
      context.dependOnInheritedWidgetOfExactType<Scope>()!.notifier!;
}

void notice(BuildContext context, String text) {
  ScaffoldMessenger.of(context)
    ..hideCurrentSnackBar()
    ..showSnackBar(SnackBar(content: Text(text)));
}

Future<void> openLink(BuildContext context, Uri link) async {
  final s = Scope.of(context);
  try {
    await s.phone.open(link);
  } catch (_) {
    if (context.mounted) {
      notice(
        context,
        s.tr('ಲಿಂಕ್ ತೆರೆಯಲು ಸಾಧ್ಯವಾಗಲಿಲ್ಲ.', 'Could not open this link.'),
      );
    }
  }
}
