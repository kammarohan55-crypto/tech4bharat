import 'package:material_ui/material_ui.dart';

import 'service.dart';
import 'settings.dart';
import 'pages.dart';
import 'farmer.dart';

Future<void> main() async {
  WidgetsFlutterBinding.ensureInitialized();
  final phone = Phone();
  const defaultUrl = String.fromEnvironment(
    'MAARU_SERVER',
    defaultValue: 'http://127.0.0.1:8080',
  );
  final url = serverOrigin(await phone.read('server') ?? defaultUrl);
  runApp(
    MaaruApp(
      settings: Settings(
        Api(url),
        phone,
        kannada: await phone.read('language') != 'en',
      ),
    ),
  );
}

class MaaruApp extends StatelessWidget {
  const MaaruApp({super.key, required this.settings});
  final Settings settings;
  @override
  Widget build(BuildContext context) => Scope(
    settings: settings,
    child: ListenableBuilder(
      listenable: settings,
      builder: (_, _) => MaterialApp(
        title: 'Maaru-Mitra',
        debugShowCheckedModeBanner: false,
        locale: Locale(settings.lang),
        supportedLocales: const [Locale('kn'), Locale('en')],
        localizationsDelegates: GlobalMaterialLocalizations.delegates,
        theme: ThemeData(
          colorScheme: ColorScheme.fromSeed(seedColor: const Color(0xff215c43)),
          scaffoldBackgroundColor: const Color(0xfff8f6ee),
          useMaterial3: true,
          inputDecorationTheme: const InputDecorationTheme(
            border: OutlineInputBorder(),
          ),
          filledButtonTheme: FilledButtonThemeData(
            style: FilledButton.styleFrom(minimumSize: const Size(48, 50)),
          ),
        ),
        home: const Home(),
      ),
    ),
  );
}

enum Section {
  farmer(Icons.agriculture, 'ಮಾರುಕಟ್ಟೆ ಹುಡುಕಿ', 'Where to sell'),
  prices(Icons.storefront, 'ಮಂಡಿ ಬೆಲೆಗಳು', 'Market prices'),
  store(Icons.warehouse_outlined, 'ಸಂಗ್ರಹ ಮತ್ತು ಮಾರಾಟ', 'Store outlook'),
  news(Icons.campaign_outlined, 'ಇಂದಿನ ಕೃಷಿ ಸುದ್ದಿ', 'Farm Brief'),
  schemes(
    Icons.account_balance_outlined,
    'ಸರ್ಕಾರಿ ಯೋಜನೆಗಳು',
    'Government schemes',
  ),
  evidence(Icons.query_stats, 'ಸಂಶೋಧನಾ ಫಲಿತಾಂಶಗಳು', 'Research evidence');

  const Section(this.icon, this.kn, this.en);
  final IconData icon;
  final String kn, en;
}

class Home extends StatelessWidget {
  const Home({super.key});
  @override
  Widget build(BuildContext context) {
    final s = Scope.of(context);
    return Scaffold(
      appBar: AppBar(
        title: Text(s.tr('ಮಾರು ಮಿತ್ರ', 'Maaru-Mitra')),
        actions: [
          TextButton(
            onPressed: s.toggle,
            child: Text(s.tr('English', 'ಕನ್ನಡ')),
          ),
          IconButton(
            tooltip: s.tr('ಸಂಪರ್ಕ', 'Connection'),
            icon: const Icon(Icons.settings_outlined),
            onPressed: () => Navigator.push(
              context,
              MaterialPageRoute(builder: (_) => const ConnectionPage()),
            ),
          ),
        ],
      ),
      body: SafeArea(
        child: ListView(
          padding: const EdgeInsets.all(16),
          children: [
            Padding(
              padding: const EdgeInsets.only(bottom: 12),
              child: Text(
                s.tr('ಇಂದು ಏನು ತಿಳಿಯಬೇಕು?', 'What do you need today?'),
                style: Theme.of(context).textTheme.headlineSmall,
              ),
            ),
            for (final section in Section.values)
              Card(
                child: ListTile(
                  minVerticalPadding: 16,
                  leading: Icon(section.icon),
                  title: Text(s.tr(section.kn, section.en)),
                  trailing: const Icon(Icons.chevron_right),
                  onTap: () => Navigator.push(
                    context,
                    MaterialPageRoute(
                      builder: (_) => Scaffold(
                        appBar: AppBar(
                          title: Text(s.tr(section.kn, section.en)),
                        ),
                        body: SafeArea(
                          child: section == Section.farmer
                              ? const FarmerPage()
                              : FeedPage(section: section),
                        ),
                      ),
                    ),
                  ),
                ),
              ),
            TextButton.icon(
              onPressed: () => openLink(context, s.api.origin),
              icon: const Icon(Icons.open_in_browser),
              label: Text(
                s.tr(
                  'ಧ್ವನಿ, ಫೋಟೋ ಮತ್ತು ಇತರ ವೆಬ್ ಸೇವೆಗಳು',
                  'Voice, photo and more on the website',
                ),
              ),
            ),
          ],
        ),
      ),
    );
  }
}

class ConnectionPage extends StatefulWidget {
  const ConnectionPage({super.key});
  @override
  State<ConnectionPage> createState() => _ConnectionPageState();
}

class _ConnectionPageState extends State<ConnectionPage> {
  final field = TextEditingController();
  String? error;
  bool started = false, busy = false;
  @override
  void didChangeDependencies() {
    super.didChangeDependencies();
    if (!started) {
      field.text = Scope.of(context).api.origin.origin;
      started = true;
    }
  }

  @override
  void dispose() {
    field.dispose();
    super.dispose();
  }

  Future<void> save() async {
    final s = Scope.of(context);
    setState(() {
      error = null;
      busy = true;
    });
    try {
      final url = serverOrigin(field.text);
      final catalog = await Api(url).get('sell/crops');
      if (catalog['main'] is! List) throw StateError('Unexpected API');
      await s.changeServer(url);
      if (mounted) Navigator.pop(context);
    } on FormatException {
      if (mounted) {
        setState(
          () => error = s.tr(
            'HTTPS ಸರ್ವರ್ ವಿಳಾಸ ನಮೂದಿಸಿ.',
            'Enter an HTTPS server address or a local test address.',
          ),
        );
      }
    } catch (_) {
      if (mounted) {
        setState(
          () => error = s.tr(
            'ಸರ್ವರ್ ಸಿಗಲಿಲ್ಲ. ವಿಳಾಸ ಮತ್ತು ಸಂಪರ್ಕ ಪರಿಶೀಲಿಸಿ.',
            'Could not reach Maaru-Mitra. Check the address and connection.',
          ),
        );
      }
    } finally {
      if (mounted) setState(() => busy = false);
    }
  }

  @override
  Widget build(BuildContext context) {
    final s = Scope.of(context);
    return Scaffold(
      appBar: AppBar(title: Text(s.tr('ಸಂಪರ್ಕ', 'Connection'))),
      body: SafeArea(
        child: ListView(
          padding: const EdgeInsets.all(16),
          children: [
            Text(
              s.tr(
                'ನಿಮ್ಮ ತಂಡದ ಮಾರು ಮಿತ್ರ ಸರ್ವರ್ ವಿಳಾಸ ನಮೂದಿಸಿ.',
                'Enter the address of your team’s Maaru-Mitra server.',
              ),
            ),
            const SizedBox(height: 16),
            TextField(
              controller: field,
              keyboardType: TextInputType.url,
              autocorrect: false,
              enabled: !busy,
              decoration: InputDecoration(
                labelText: s.tr('ಸರ್ವರ್ ವಿಳಾಸ', 'Server address'),
                errorText: error,
                errorMaxLines: 4,
              ),
            ),
            const SizedBox(height: 12),
            FilledButton(
              onPressed: busy ? null : save,
              child: Text(
                busy
                    ? s.tr('ಪರಿಶೀಲಿಸಲಾಗುತ್ತಿದೆ…', 'Checking…')
                    : s.tr('ಪರಿಶೀಲಿಸಿ ಉಳಿಸಿ', 'Test and save'),
              ),
            ),
          ],
        ),
      ),
    );
  }
}
