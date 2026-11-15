import 'dart:convert';

import 'package:flutter/material.dart';
import 'package:flutter/services.dart';
import 'package:share_plus/share_plus.dart';
import 'package:url_launcher/url_launcher.dart';

import 'api.dart';

part 'brief_card.dart';

const ink = Color(0xFF241813),
    muted = Color(0xFF6C6661),
    clay = Color(0xFFB74420);
const cream = Color(0xFFFCF9F4),
    line = Color(0xFFE7DED5),
    soft = Color(0xFFF7EFE7);

void main() {
  WidgetsFlutterBinding.ensureInitialized();
  SystemChrome.setSystemUIOverlayStyle(const SystemUiOverlayStyle(
    statusBarColor: cream,
    statusBarIconBrightness: Brightness.dark,
    statusBarBrightness: Brightness.light,
    systemNavigationBarColor: cream,
    systemNavigationBarIconBrightness: Brightness.dark,
  ));
  runApp(
  MaterialApp(
    title: 'TechWatch',
    debugShowCheckedModeBanner: false,
    theme: ThemeData(
      useMaterial3: true,
      scaffoldBackgroundColor: cream,
      colorScheme: ColorScheme.fromSeed(seedColor: clay, surface: cream),
      appBarTheme: const AppBarTheme(
        backgroundColor: cream,
        foregroundColor: ink,
      ),
      textTheme: const TextTheme(
        headlineLarge: TextStyle(
          fontFamily: 'serif',
          fontSize: 33,
          height: 1.06,
          color: ink,
        ),
        headlineMedium: TextStyle(
          fontFamily: 'serif',
          fontSize: 27,
          height: 1.1,
          color: ink,
        ),
        bodyMedium: TextStyle(fontSize: 14, height: 1.35, color: ink),
      ),
    ),
    home: const Boot(),
  ),
  );
}

class Boot extends StatefulWidget {
  const Boot({super.key});
  @override
  State<Boot> createState() => _BootState();
}

class _BootState extends State<Boot> {
  TechWatchApi? api;
  Map<String, dynamic> catalog = {}, prefs = {};
  String? error;
  @override
  void initState() {
    super.initState();
    load();
  }

  Future<void> load() async {
    try {
      final client = await TechWatchApi.open();
      final values = await Future.wait([
        client.cachedMap('/v1/catalog', 'catalog'),
        client.cachedMap('/v1/preferences', 'preferences'),
      ]);
      if (mounted) {
        setState(() {
          api = client;
          catalog = values[0];
          prefs = values[1];
          error = null;
        });
      }
    } catch (_) {
      if (mounted) {
        setState(
          () => error =
              'Could not reach TechWatch. Check your connection and retry.',
        );
      }
    }
  }

  @override
  Widget build(BuildContext context) {
    if (api != null) {
      return prefs['onboarded'] == true
          ? Home(
              api: api!,
              catalog: catalog,
              prefs: prefs,
              onReset: () => setState(() => prefs = {}),
            )
          : Onboarding(
              api: api!,
              catalog: catalog,
              initial: prefs,
              done: (value) => setState(() => prefs = value),
            );
    }
    return Scaffold(
      body: Center(
        child: Column(
          mainAxisSize: MainAxisSize.min,
          children: [
            Image.asset('assets/branding/techwatch-monogram.png', width: 80),
            const SizedBox(height: 20),
            if (error == null)
              const CircularProgressIndicator(color: clay)
            else ...[
              Padding(
                padding: const EdgeInsets.all(24),
                child: Text(error!, textAlign: TextAlign.center),
              ),
              TextButton(onPressed: load, child: const Text('Retry')),
            ],
          ],
        ),
      ),
    );
  }
}

class Brand extends StatelessWidget {
  const Brand({super.key, this.width = 165});
  final double width;
  @override
  Widget build(BuildContext context) => Image.asset(
    'assets/branding/techwatch-lockup.png',
    width: width,
    fit: BoxFit.contain,
    alignment: Alignment.centerLeft,
    semanticLabel: 'TechWatch',
  );
}

class ActionButton extends StatelessWidget {
  const ActionButton(
    this.label,
    this.action, {
    super.key,
    this.icon = Icons.arrow_forward,
  });
  final String label;
  final VoidCallback? action;
  final IconData icon;
  @override
  Widget build(BuildContext context) => SizedBox(
    width: double.infinity,
    height: 48,
    child: FilledButton(
      onPressed: action,
      style: FilledButton.styleFrom(
        backgroundColor: clay,
        shape: RoundedRectangleBorder(borderRadius: BorderRadius.circular(11)),
      ),
      child: Row(
        mainAxisAlignment: MainAxisAlignment.center,
        children: [
          Text(
            label,
            style: const TextStyle(fontWeight: FontWeight.w600, fontSize: 15),
          ),
          const SizedBox(width: 8),
          Icon(icon, size: 18),
        ],
      ),
    ),
  );
}

IconData iconFor(String label) {
  final s = label.toLowerCase();
  if (s.contains('security')) return Icons.shield_outlined;
  if (s.contains('ai') || s.contains('model') || s.contains('openai')) {
    return Icons.psychology_outlined;
  }
  if (s.contains('cloud') || s.contains('aws') || s.contains('azure')) {
    return Icons.cloud_outlined;
  }
  if (s.contains('kubernetes') || s.contains('docker')) {
    return Icons.view_in_ar_outlined;
  }
  if (s.contains('database') || s.contains('postgres')) {
    return Icons.storage_outlined;
  }
  if (s.contains('frontend') || s.contains('react')) return Icons.web_outlined;
  if (s.contains('observability') || s.contains('sre')) {
    return Icons.monitor_heart_outlined;
  }
  if (s.contains('engineer') || s.contains('backend') || s.contains('python')) {
    return Icons.code;
  }
  return Icons.layers_outlined;
}

String briefingImageFor(Map<String, dynamic> item) {
  final technology = item['technology']?.toString() ?? '';
  final type = item['type']?.toString() ?? '';
  if (technology == 'Python') return 'python-release.webp';
  if (type == 'security') return 'security-v2.webp';
  if (technology == 'OpenAI' || type == 'model') return 'ai-model-v2.webp';
  if (technology == 'Kubernetes') return 'kubernetes-v2.webp';
  return 'technology-update.webp';
}

Widget briefingImage(Map<String, dynamic> item) {
  final filename = briefingImageFor(item);
  return Image.asset(
    'assets/images/$filename',
    width: double.infinity,
    height: double.infinity,
    fit: BoxFit.cover,
  );
}

Widget techMark(String label, {double size = 25}) {
  const brands = <String, String>{
    'python': 'python',
    'typescript': 'typescript',
    'php': 'php',
    'kubernetes': 'kubernetes',
    'aws': 'aws',
    'openai': 'openai',
    'anthropic': 'anthropic',
    'react': 'react',
    'node.js': 'nodedotjs',
    'postgresql': 'postgresql',
    'redis': 'redis',
    'grafana': 'grafana',
    'fastapi': 'fastapi',
    'vue': 'vuedotjs',
    'terraform': 'terraform',
    'laravel': 'laravel',
    'elasticsearch': 'elasticsearch',
    'linux': 'linux',
    'mysql': 'mysql',
    'mongodb': 'mongodb',
    'kafka': 'apachekafka',
  };
  final brand = brands[label.toLowerCase()];
  if (brand != null) {
    return Image.asset(
      'assets/brands/$brand.png',
      width: size,
      height: size,
      fit: BoxFit.contain,
      semanticLabel: label,
    );
  }
  return Icon(iconFor(label), color: clay, size: size);
}

class ChoiceTile extends StatelessWidget {
  const ChoiceTile({
    super.key,
    required this.label,
    required this.selected,
    required this.tap,
  });
  final String label;
  final bool selected;
  final VoidCallback tap;
  @override
  Widget build(BuildContext context) => InkWell(
    onTap: tap,
    borderRadius: BorderRadius.circular(12),
    child: Container(
      padding: const EdgeInsets.all(12),
      decoration: BoxDecoration(
        color: selected ? const Color(0xFFFFF7F1) : Colors.white,
        border: Border.all(
          color: selected ? clay : line,
          width: selected ? 1.5 : 1,
        ),
        borderRadius: BorderRadius.circular(12),
      ),
      child: Column(
        crossAxisAlignment: CrossAxisAlignment.start,
        mainAxisAlignment: MainAxisAlignment.spaceBetween,
        children: [
          Row(
            mainAxisAlignment: MainAxisAlignment.spaceBetween,
            children: [
              techMark(label),
              Icon(
                selected ? Icons.check_circle : Icons.circle_outlined,
                color: selected ? clay : muted,
                size: 19,
              ),
            ],
          ),
          Text(
            label,
            maxLines: 2,
            overflow: TextOverflow.ellipsis,
            style: const TextStyle(fontSize: 13),
          ),
        ],
      ),
    ),
  );
}

class Onboarding extends StatefulWidget {
  const Onboarding({
    super.key,
    required this.api,
    required this.catalog,
    required this.initial,
    required this.done,
  });
  final TechWatchApi api;
  final Map<String, dynamic> catalog, initial;
  final ValueChanged<Map<String, dynamic>> done;
  @override
  State<Onboarding> createState() => _OnboardingState();
}

class _OnboardingState extends State<Onboarding> {
  int step = 0;
  String search = '';
  bool saving = false;
  final expandedGroups = <String>{'Languages & runtimes', 'Platforms & cloud', 'AI providers & APIs'};
  late final roles = strings(widget.initial['roles']).toSet();
  late final topics = strings(widget.initial['topics']).toSet();
  late final follows = strings(widget.initial['follows']).toSet();
  late final signals = strings(widget.initial['signals']).toSet();
  void toggle(Set<String> set, String value) =>
      setState(() => set.contains(value) ? set.remove(value) : set.add(value));
  Future<void> finish() async {
    if (saving) return;
    setState(() => saving = true);
    final data = <String, dynamic>{
      ...widget.initial,
      'roles': roles.toList(),
      'topics': topics.toList(),
      'follows': follows.toList(),
      'signals': signals.toList(),
      'alert_delivery': 'in_app',
      'onboarded': true,
    };
    try {
      final value = Map<String, dynamic>.from(
        await widget.api.request('/v1/preferences', method: 'PUT', body: data)
            as Map,
      );
      await widget.api.storage.setString('preferences', jsonEncode(value));
      widget.done(value);
    } catch (_) {
      if (mounted) {
        ScaffoldMessenger.of(context).showSnackBar(
          const SnackBar(content: Text('Could not save setup. Try again.')),
        );
      }
    } finally {
      if (mounted) setState(() => saving = false);
    }
  }

  @override
  Widget build(BuildContext context) {
    final choices =
        strings(
              widget.catalog[step == 0
                  ? 'roles'
                  : step == 1
                  ? 'topics'
                  : 'technologies'],
            )
            .where((item) => item.toLowerCase().contains(search.toLowerCase()))
            .toList();
    return Scaffold(
      body: SafeArea(
        child: Padding(
          padding: const EdgeInsets.fromLTRB(20, 12, 20, 15),
          child: Column(
            crossAxisAlignment: CrossAxisAlignment.start,
            children: [
              Row(
                children: [
                  if (step == 0)
                    const Brand(width: 146)
                  else
                    IconButton(
                      onPressed: () => setState(() {
                        step--;
                        search = '';
                      }),
                      icon: const Icon(Icons.arrow_back_ios_new, size: 19),
                    ),
                  const Spacer(),
                  ...List.generate(
                    4,
                    (i) => Container(
                      width: 20,
                      height: 5,
                      margin: const EdgeInsets.only(left: 4),
                      decoration: BoxDecoration(
                        color: i <= step ? clay : line,
                        borderRadius: BorderRadius.circular(9),
                      ),
                    ),
                  ),
                  const SizedBox(width: 9),
                  Text(
                    '${step + 1}/4',
                    style: const TextStyle(fontSize: 12, color: muted),
                  ),
                  if (step > 0)
                    TextButton(
                      onPressed: finish,
                      child: const Text('Skip', style: TextStyle(color: muted, fontSize: 12)),
                    ),
                ],
              ),
              if (step == 0) ...[
                SizedBox(
                  height: 265,
                  child: Row(
                    children: [
                      const Expanded(
                        flex: 5,
                        child: Column(
                          mainAxisAlignment: MainAxisAlignment.center,
                          crossAxisAlignment: CrossAxisAlignment.start,
                          children: [
                            Text('Stay ahead\nin tech.', style: TextStyle(fontFamily: 'serif', fontSize: 36, height: 1.06, color: ink)),
                            SizedBox(height: 11),
                            Text('Software, AI, cloud and security updates—clearly explained for your work.', style: TextStyle(fontSize: 13.5, color: muted, height: 1.45)),
                          ],
                        ),
                      ),
                      Expanded(
                        flex: 4,
                        child: Image.asset('assets/images/onboarding-briefings.webp', height: 220, fit: BoxFit.contain),
                      ),
                    ],
                  ),
                ),
                const Text(
                  'What best describes your work?',
                  style: TextStyle(fontFamily: 'serif', fontSize: 24),
                ),
                const Text(
                  'Choose more than one.',
                  style: TextStyle(color: muted, fontSize: 14),
                ),
                const SizedBox(height: 12),
              ] else ...[
                const SizedBox(height: 25),
                Text(
                  ['','What should we watch?','Follow your stack.','Choose your Alerts'][step],
                  style: Theme.of(context).textTheme.headlineLarge,
                ),
                const SizedBox(height: 8),
                Text(
                  ['', 'Choose the areas relevant to your work.', 'Follow technologies you use or want to watch.', 'Keep alerts useful and focused.'][step],
                  style: const TextStyle(color: muted, fontSize: 15, height: 1.3),
                ),
                const SizedBox(height: 18),
              ],
              if (step == 1 || step == 2)
                Padding(
                  padding: const EdgeInsets.only(bottom: 12),
                  child: TextField(
                    onChanged: (value) => setState(() => search = value),
                    decoration: InputDecoration(
                      prefixIcon: const Icon(Icons.search),
                      hintText: step == 1
                          ? 'Search focus areas...'
                          : 'Search technologies...',
                      filled: true,
                      fillColor: Colors.white,
                      border: OutlineInputBorder(
                        borderRadius: BorderRadius.circular(12),
                      ),
                    ),
                  ),
                ),
              Expanded(
                child: step == 3
                    ? alerts()
                    : step == 2
                    ? stackChoices(choices)
                    : GridView.builder(
                        itemCount: choices.length,
                        gridDelegate:
                            const SliverGridDelegateWithFixedCrossAxisCount(
                              crossAxisCount: 2,
                              crossAxisSpacing: 10,
                              mainAxisSpacing: 10,
                              childAspectRatio: 1.52,
                            ),
                        itemBuilder: (_, i) {
                          final item = choices[i];
                          final set = step == 0
                              ? roles
                              : step == 1
                              ? topics
                              : follows;
                          return ChoiceTile(
                            label: item,
                            selected: set.contains(item),
                            tap: () => toggle(set, item),
                          );
                        },
                      ),
              ),
              const SizedBox(height: 9),
              ActionButton(
                step == 3 ? 'Open my Feed' : 'Continue',
                saving
                    ? null
                    : () {
                        if (step < 3) {
                          setState(() {
                            step++;
                            search = '';
                          });
                        } else {
                          finish();
                        }
                      },
              ),
              if (step == 0)
                Center(
                  child: TextButton(
                    onPressed: finish,
                    child: const Text(
                      'Skip setup',
                      style: TextStyle(color: muted),
                    ),
                  ),
                ),
            ],
          ),
        ),
      ),
    );
  }

  Widget stackChoices(List<String> available) {
    const groups = <String, List<String>>{
      'Languages & runtimes': ['Python','TypeScript','PHP','Node.js','Go','Java','Rust','Ruby','.NET','Kotlin','Swift'],
      'Platforms & cloud': ['Kubernetes','AWS','Google Cloud','Azure','Cloudflare','Akamai','HashiCorp','Terraform','Docker','Linux'],
      'AI providers & APIs': ['OpenAI','Anthropic','AI models'],
      'Frameworks & libraries': ['React','Django','FastAPI','Spring','Angular','Next.js','Vue','Laravel'],
      'Databases & streaming': ['PostgreSQL','Redis','Elasticsearch','MySQL','MongoDB','Kafka'],
      'Developer tools': ['GitHub'],
      'Observability': ['Grafana'],
    };
    final sections = groups.entries
        .map((entry) => MapEntry(entry.key, entry.value.where(available.contains).toList()))
        .where((entry) => entry.value.isNotEmpty)
        .toList();
    return ListView(
      children: [
        for (final group in sections) ...[
          Container(
            margin: const EdgeInsets.only(bottom: 9),
            decoration: BoxDecoration(
              color: Colors.white,
              border: Border.all(color: line),
              borderRadius: BorderRadius.circular(11),
            ),
            child: Column(
              children: [
                InkWell(
                  onTap: () => setState(() => expandedGroups.contains(group.key)
                      ? expandedGroups.remove(group.key)
                      : expandedGroups.add(group.key)),
                  child: Container(
                    height: 42,
                    padding: const EdgeInsets.symmetric(horizontal: 12),
                    alignment: Alignment.center,
                    child: Row(children: [
                      Expanded(child: Text(group.key, style: const TextStyle(fontSize: 14, fontWeight: FontWeight.w600))),
                      Icon(search.isNotEmpty || expandedGroups.contains(group.key)
                          ? Icons.keyboard_arrow_up : Icons.keyboard_arrow_right, size: 19, color: ink),
                    ]),
                  ),
                ),
                if (search.isNotEmpty || expandedGroups.contains(group.key))
                  for (final item in group.value)
                    InkWell(
                      onTap: () => toggle(follows, item),
                      child: Container(
                        height: 40,
                        padding: const EdgeInsets.symmetric(horizontal: 12),
                        decoration: const BoxDecoration(border: Border(top: BorderSide(color: Color(0xFFF1ECE7)))),
                        child: Row(children: [
                          SizedBox(width: 27, height: 27, child: Center(child: techMark(item, size: 25))),
                          const SizedBox(width: 10),
                          Expanded(child: Text(item, style: const TextStyle(fontSize: 13, color: ink))),
                          Container(
                            width: 20,
                            height: 20,
                            alignment: Alignment.center,
                            decoration: BoxDecoration(
                              color: follows.contains(item) ? clay : Colors.white,
                              border: Border.all(color: follows.contains(item) ? clay : const Color(0xFFBFB6AF)),
                              borderRadius: BorderRadius.circular(4),
                            ),
                            child: follows.contains(item) ? const Icon(Icons.check, color: Colors.white, size: 15) : null,
                          ),
                        ]),
                      ),
                    ),
              ],
            ),
          ),
        ],
        if (sections.isEmpty)
          const Padding(padding: EdgeInsets.all(12), child: Text('No technologies match your search.', style: TextStyle(color: muted))),
        Row(children: [
          Expanded(child: Text('${follows.length} technologies selected', style: const TextStyle(color: muted, fontSize: 12))),
          TextButton(onPressed: () => setState(follows.clear), child: const Text('Clear all', style: TextStyle(color: clay, fontSize: 12))),
        ]),
      ],
    );
  }

  Widget alerts() => ListView(
    children: [
      for (final item in const [
        (
          'Security',
          'Security advisories',
          'Vulnerabilities, security updates and important mitigations.',
          Icons.shield_outlined,
        ),
        (
          'Breaking changes',
          'Breaking changes & deprecations',
          'Changes that may affect your work.',
          Icons.warning_amber_outlined,
        ),
        (
          'Major releases',
          'Major releases',
          'Notable releases from projects and platforms.',
          Icons.inventory_2_outlined,
        ),
        (
          'AI model / API updates',
          'AI model & API updates',
          'New models, APIs and developer tooling.',
          Icons.psychology_outlined,
        ),
      ])
        InkWell(
          onTap: () => toggle(signals, item.$1),
          child: Container(
            margin: const EdgeInsets.only(bottom: 9),
            padding: const EdgeInsets.all(13),
            decoration: BoxDecoration(
              color: Colors.white,
              border: Border.all(color: line),
              borderRadius: BorderRadius.circular(12),
            ),
            child: Row(
              children: [
                Icon(item.$4, color: ink),
                const SizedBox(width: 12),
                Expanded(
                  child: Column(
                    crossAxisAlignment: CrossAxisAlignment.start,
                    children: [
                      Text(
                        item.$2,
                        style: const TextStyle(fontWeight: FontWeight.w600),
                      ),
                      Text(
                        item.$3,
                        style: const TextStyle(fontSize: 12, color: muted),
                      ),
                    ],
                  ),
                ),
                Icon(
                  signals.contains(item.$1)
                      ? Icons.check_box
                      : Icons.check_box_outline_blank,
                  color: clay,
                ),
              ],
            ),
          ),
        ),
      const SizedBox(height: 13),
      const Text(
        'How should we deliver alerts?',
        style: TextStyle(fontFamily: 'serif', fontSize: 21),
      ),
      const ListTile(
        leading: Icon(Icons.radio_button_checked, color: clay),
        title: Text('In-app only'),
        subtitle: Text('See updates in your TechWatch feed.'),
      ),
      const ListTile(
        enabled: false,
        leading: Icon(Icons.radio_button_unchecked),
        title: Text('Push alerts'),
        subtitle: Text('Get notified on this device.'),
      ),
      const Padding(
        padding: EdgeInsets.all(10),
        child: Text(
          'Push alerts are not available in this preview.',
          style: TextStyle(color: muted, fontSize: 12),
        ),
      ),
    ],
  );
}

class Home extends StatefulWidget {
  const Home({
    super.key,
    required this.api,
    required this.catalog,
    required this.prefs,
    required this.onReset,
  });
  final TechWatchApi api;
  final Map<String, dynamic> catalog, prefs;
  final VoidCallback onReset;
  @override
  State<Home> createState() => _HomeState();
}

class _HomeState extends State<Home> {
  int destination = 0, section = 0, focus = 0;
  bool listMode = false, loading = true;
  String query = '';
  final topicFilters = List<String>.filled(4, '');
  final technologyFilters = List<String>.filled(4, '');
  final stackView = <String>{};
  String? error;
  List<Map<String, dynamic>> items = [], saved = [], searchResults = [];
  Map<String, dynamic>? health;
  String? healthError;
  final pagerKey = GlobalKey<EditorialPagerState>();
  final searchController = TextEditingController();
  static const sections = ['Feed', 'Your Stack', 'Trending', 'AI'];
  static const sectionIds = ['feed', 'stack', 'trending', 'ai'];
  @override
  void initState() {
    super.initState();
    refresh();
    loadSaved();
    loadHealth();
  }

  @override
  void dispose() {
    searchController.dispose();
    super.dispose();
  }

  Future<void> refresh() async {
    setState(() {
      loading = true;
      error = null;
    });
    try {
      final parameters = <String, List<String>>{'section': [sectionIds[section]]};
      if (section == 1 && stackView.isNotEmpty) {
        parameters['technology'] = stackView.toList();
      } else if (section != 1 && topicFilters[section].isNotEmpty) {
        parameters['topic'] = [topicFilters[section]];
      } else if (section != 1 && technologyFilters[section].isNotEmpty) {
        parameters['technology'] = [technologyFilters[section]];
      }
      final query = parameters.entries
          .expand((entry) => entry.value.map((value) =>
              '${Uri.encodeQueryComponent(entry.key)}=${Uri.encodeQueryComponent(value)}'))
          .join('&');
      final path = '/v1/feed?$query';
      final data = await widget.api.cachedMap(
        path,
        'feed_${sectionIds[section]}_${parameters.toString()}',
      );
      if (mounted) {
        setState(() {
          items = records(data['items']);
          focus = 0;
          loading = false;
        });
        WidgetsBinding.instance.addPostFrameCallback((_) {
          if (mounted) pagerKey.currentState?.jumpToPage(0);
        });
      }
    } catch (_) {
      if (mounted) {
        setState(() {
          loading = false;
          error = 'Feed unavailable. Pull to retry.';
        });
      }
    }
  }

  Future<void> loadSaved() async {
    try {
      final data = await widget.api.getMap('/v1/bookmarks');
      if (mounted) setState(() => saved = records(data['items']));
    } catch (_) {
      if (mounted) {
        ScaffoldMessenger.of(context).showSnackBar(
          const SnackBar(content: Text('Could not load saved briefings.')),
        );
      }
    }
  }

  Future<void> loadHealth() async {
    try {
      final result = await widget.api.getMap('/v1/service-health');
      if (mounted) setState(() { health = result; healthError = null; });
    } catch (_) {
      if (mounted) setState(() => healthError = 'Service health is unavailable. Retry shortly.');
    }
  }

  Future<void> bookmark(Map<String, dynamic> item) async {
    final id = item['id'].toString(),
        wasSaved = saved.any((i) => i['id'] == id);
    try {
      await widget.api.request(
        '/v1/bookmarks/${Uri.encodeComponent(id)}',
        method: wasSaved ? 'DELETE' : 'PUT',
      );
      if (mounted) {
        setState(() {
          if (wasSaved) {
            saved.removeWhere((i) => i['id'] == id);
          } else {
            saved.add(item);
          }
        });
      }
      if (mounted) {
        ScaffoldMessenger.of(context).showSnackBar(
          SnackBar(
            content: Text(wasSaved ? 'Removed from Saved' : 'Saved briefing'),
          ),
        );
      }
    } catch (_) {
      if (mounted) {
        ScaffoldMessenger.of(context).showSnackBar(
          const SnackBar(content: Text('Could not update Saved.')),
        );
      }
    }
  }

  Future<void> search(String value) async {
    setState(() => query = value);
    if (value.trim().isEmpty) {
      setState(() => searchResults = []);
      return;
    }
    try {
      final data = await widget.api.getMap(
        '/v1/search?q=${Uri.encodeQueryComponent(value.trim())}',
      );
      if (mounted && query == value) {
        setState(() => searchResults = records(data['stories']));
      }
    } catch (_) {
      if (mounted) {
        ScaffoldMessenger.of(context)
            .showSnackBar(const SnackBar(content: Text('Search unavailable.')));
      }
    }
  }

  Future<void> openSource(Map<String, dynamic> item) async {
    final raw = item['source_url']?.toString();
    if (raw == null || raw.isEmpty) return;
    final url = Uri.tryParse(raw);
    if (url == null || url.scheme != 'https') return;
    if (!await launchUrl(url, mode: LaunchMode.externalApplication) &&
        mounted) {
      ScaffoldMessenger.of(context).showSnackBar(
        const SnackBar(content: Text('Could not open official source.')),
      );
    }
  }

  Future<void> shareBrief(Map<String, dynamic> item) async {
    final title = item['title']?.toString() ?? 'TechWatch briefing';
    final summary = item['summary']?.toString() ?? '';
    final source = item['source_url']?.toString();
    final label = item['fictional'] == true ? 'FICTIONAL SAMPLE: ' : '';
    final text = '$label$title\n$summary${source == null ? '' : '\n$source'}';
    await SharePlus.instance.share(ShareParams(text: text, subject: title));
  }

  void goSection(int value) {
    setState(() => section = value);
    refresh();
  }

  void goDestination(int value) {
    setState(() => destination = value);
    if (value == 2) loadHealth();
    if (value == 3) loadSaved();
  }

  @override
  Widget build(BuildContext context) => Scaffold(
    body: SafeArea(
      child: Column(
        children: [
          if (destination == 0) ...[
            header(),
            tabs(),
            controls(),
            Expanded(child: feedBody()),
          ] else ...[
            header(),
            if (destination == 1)
              Expanded(child: explore())
            else if (destination == 2)
              Expanded(child: healthScreen())
            else
              Expanded(child: savedScreen()),
          ],
        ],
      ),
    ),
    bottomNavigationBar: bottomNav(),
  );
  Widget bottomNav() {
    const labels = ['Briefs', 'Explore', 'Health', 'Saved'];
    const icons = [
      Icons.article_outlined,
      Icons.explore_outlined,
      Icons.monitor_heart_outlined,
      Icons.bookmark_outline,
    ];
    final issueCount = health?['active_count'] as int? ?? 0;
    return Container(
      decoration: const BoxDecoration(
        color: Color(0xFFFFFDFB),
        border: Border(top: BorderSide(color: line)),
        boxShadow: [BoxShadow(color: Color(0x0C38220D), blurRadius: 12)],
      ),
      child: SafeArea(
        top: false,
        child: SizedBox(
          height: 62,
          child: Row(
            children: List.generate(4, (i) {
              final selected = destination == i;
              final color = selected ? clay : muted;
              return Expanded(
                child: InkWell(
                  onTap: () => goDestination(i),
                  child: Column(
                    mainAxisAlignment: MainAxisAlignment.center,
                    children: [
                      Stack(
                        clipBehavior: Clip.none,
                        children: [
                          Icon(icons[i], size: 22, color: color),
                          if (i == 2 && issueCount > 0)
                            Positioned(
                              top: -7,
                              right: -9,
                              child: Container(
                                constraints: const BoxConstraints(minWidth: 16),
                                height: 16,
                                padding: const EdgeInsets.symmetric(horizontal: 3),
                                alignment: Alignment.center,
                                decoration: BoxDecoration(
                                  color: clay,
                                  borderRadius: BorderRadius.circular(9),
                                  border: Border.all(color: Colors.white),
                                ),
                                child: Text(
                                  issueCount > 9 ? '9+' : '$issueCount',
                                  style: const TextStyle(
                                    color: Colors.white,
                                    fontSize: 9,
                                    fontWeight: FontWeight.w700,
                                    height: 1,
                                  ),
                                ),
                              ),
                            ),
                        ],
                      ),
                      const SizedBox(height: 3),
                      Text(
                        labels[i],
                        style: TextStyle(
                          color: color,
                          fontSize: 11,
                          fontWeight: selected ? FontWeight.w700 : FontWeight.w400,
                        ),
                      ),
                    ],
                  ),
                ),
              );
            }),
          ),
        ),
      ),
    );
  }
  Widget header() => Container(
    height: 74,
    padding: const EdgeInsets.symmetric(horizontal: 17),
    child: Row(
      children: [
        const Brand(width: 145),
        const Spacer(),
        IconButton(
          tooltip: 'Search',
          onPressed: () => goDestination(1),
          icon: const Icon(Icons.search),
        ),
        IconButton(
          tooltip: 'Settings',
          onPressed: () => Navigator.of(context)
              .push(
                MaterialPageRoute(
                  builder: (_) => Settings(
                    api: widget.api,
                    prefs: widget.prefs,
                    catalog: widget.catalog,
                    onReset: widget.onReset,
                  ),
                ),
              )
              .then((_) => refresh()),
          icon: const Icon(Icons.account_circle_outlined),
        ),
      ],
    ),
  );
  Widget tabs() => Container(
    height: 47,
    decoration: const BoxDecoration(
      border: Border(bottom: BorderSide(color: line)),
    ),
    child: Row(
      children: List.generate(
        4,
        (i) => Expanded(
          child: InkWell(
            onTap: () => goSection(i),
            child: Column(
              mainAxisAlignment: MainAxisAlignment.end,
              children: [
                Text(
                  sections[i],
                  style: TextStyle(
                    color: section == i ? clay : muted,
                    fontWeight: section == i
                        ? FontWeight.w600
                        : FontWeight.w400,
                    fontSize: 13,
                  ),
                ),
                const SizedBox(height: 10),
                Container(
                  height: 2,
                  color: section == i ? clay : Colors.transparent,
                ),
              ],
            ),
          ),
        ),
      ),
    ),
  );
  Widget controls() {
    final active = section == 1
        ? stackView.isNotEmpty
        : topicFilters[section].isNotEmpty || technologyFilters[section].isNotEmpty;
    final fullLabel = section == 1
        ? stackView.isEmpty ? 'Your stack' : stackView.join(', ')
        : topicFilters[section].isNotEmpty
            ? topicFilters[section]
            : technologyFilters[section].isNotEmpty
                ? technologyFilters[section]
                : ['For you', '', 'Trending', 'AI updates'][section];
    final label = section == 1 && stackView.length > 2
        ? '${stackView.length} technologies'
        : fullLabel;
    final width = MediaQuery.sizeOf(context).width - 24;
    final filterWidth = (width * (width < 340 ? .33 : .36)).clamp(94.0, 140.0);
    final modeWidth = (width * .36).clamp(108.0, 140.0);
    Widget modeButton(bool value, IconData icon, String text) {
      final selected = listMode == value;
      return Expanded(
        child: InkWell(
          onTap: () => setState(() => listMode = value),
          borderRadius: BorderRadius.circular(7),
          child: Container(
            height: 33,
            alignment: Alignment.center,
            decoration: BoxDecoration(
              color: selected ? Colors.white : Colors.transparent,
              borderRadius: BorderRadius.circular(7),
              border: selected ? Border.all(color: const Color(0xFFECD7C8)) : null,
              boxShadow: selected
                  ? const [BoxShadow(color: Color(0x15573723), blurRadius: 5)]
                  : null,
            ),
            child: FittedBox(
              fit: BoxFit.scaleDown,
              child: Row(
                mainAxisSize: MainAxisSize.min,
                children: [
                  Icon(icon, size: 16, color: selected ? clay : muted),
                  const SizedBox(width: 4),
                  Text(
                    text,
                    style: TextStyle(
                      fontSize: 12,
                      fontWeight: selected ? FontWeight.w700 : FontWeight.w500,
                      color: selected ? clay : muted,
                    ),
                  ),
                ],
              ),
            ),
          ),
        ),
      );
    }
    return Container(
      height: 57,
      padding: const EdgeInsets.symmetric(horizontal: 12),
      child: Row(
        children: [
          SizedBox(
            width: filterWidth,
            height: 37,
            child: Tooltip(
              message: fullLabel,
              child: Material(
                color: Colors.white,
                shape: RoundedRectangleBorder(
                  side: const BorderSide(color: line),
                  borderRadius: BorderRadius.circular(10),
                ),
                child: Row(
                  children: [
                    Expanded(
                      child: InkWell(
                        onTap: filterView,
                        borderRadius: BorderRadius.circular(10),
                        child: Padding(
                          padding: const EdgeInsets.symmetric(horizontal: 7),
                          child: Row(
                            children: [
                              Expanded(
                                child: Text(
                                  label,
                                  maxLines: 1,
                                  overflow: TextOverflow.ellipsis,
                                  textAlign: TextAlign.center,
                                  style: const TextStyle(
                                    color: ink,
                                    fontSize: 12,
                                    fontWeight: FontWeight.w700,
                                  ),
                                ),
                              ),
                              const Icon(Icons.keyboard_arrow_down, size: 15, color: clay),
                            ],
                          ),
                        ),
                      ),
                    ),
                    if (active)
                      IconButton(
                        tooltip: 'Clear temporary filter',
                        icon: const Icon(Icons.close, size: 15, color: clay),
                        constraints: const BoxConstraints(minWidth: 25, minHeight: 25),
                        padding: EdgeInsets.zero,
                        onPressed: () {
                          setState(() {
                            stackView.clear();
                            topicFilters[section] = '';
                            technologyFilters[section] = '';
                          });
                          refresh();
                        },
                      ),
                  ],
                ),
              ),
            ),
          ),
          const SizedBox(width: 5),
          Expanded(
            child: !listMode && items.isNotEmpty
                ? Row(
                    mainAxisAlignment: MainAxisAlignment.center,
                    children: [
                      IconButton(
                        tooltip: 'Previous briefing',
                        onPressed: focus > 0 ? () => pagerKey.currentState?.step(-1) : null,
                        icon: const Icon(Icons.arrow_upward, size: 17),
                        color: clay,
                        constraints: const BoxConstraints(minWidth: 19, minHeight: 28),
                        padding: EdgeInsets.zero,
                      ),
                      Flexible(
                        child: Column(
                          mainAxisSize: MainAxisSize.min,
                          children: [
                            Text(
                              '${focus + 1} of ${items.length}',
                              maxLines: 1,
                              style: const TextStyle(fontSize: 11, color: ink, fontWeight: FontWeight.w700),
                            ),
                            const Text('Swipe up', maxLines: 1, style: TextStyle(fontSize: 9, color: muted)),
                          ],
                        ),
                      ),
                      IconButton(
                        tooltip: 'Next briefing',
                        onPressed: focus < items.length - 1 ? () => pagerKey.currentState?.step(1) : null,
                        icon: const Icon(Icons.arrow_downward, size: 17),
                        color: clay,
                        constraints: const BoxConstraints(minWidth: 19, minHeight: 28),
                        padding: EdgeInsets.zero,
                      ),
                    ],
                  )
                : const SizedBox.shrink(),
          ),
          const SizedBox(width: 5),
          Container(
            width: modeWidth,
            height: 39,
            padding: const EdgeInsets.all(2),
            decoration: BoxDecoration(
              color: const Color(0xFFF6F2ED),
              border: Border.all(color: const Color(0xFFEEE5DE)),
              borderRadius: BorderRadius.circular(9),
            ),
            child: Row(children: [
              modeButton(false, Icons.grid_view_outlined, 'Cards'),
              modeButton(true, Icons.format_list_bulleted, 'List'),
            ]),
          ),
        ],
      ),
    );
  }
  Widget feedBody() {
    if (loading && items.isEmpty) {
      return const Center(child: CircularProgressIndicator(color: clay));
    }
    if (error != null && items.isEmpty) return empty(error!, refresh);
    if (items.isEmpty) {
      return empty(
        section == 1
            ? 'Follow technologies in Settings to fill Your Stack.'
            : 'No reviewed briefings in this section yet.',
        refresh,
      );
    }
    if (listMode) {
      return RefreshIndicator(
        onRefresh: refresh,
        child: ListView.builder(
          itemCount: items.length,
          itemBuilder: (_, i) => storyRow(items[i], () {
            setState(() {
              focus = i;
              listMode = false;
            });
            WidgetsBinding.instance.addPostFrameCallback((_) {
              pagerKey.currentState?.jumpToPage(i);
            });
          }),
        ),
      );
    }
    return EditorialPager(
      key: pagerKey,
      items: items,
      initialIndex: focus,
      reducedMotion: widget.prefs['reduced_motion'] == true,
      onPageChanged: (i) => setState(() => focus = i),
      itemBuilder: (i) => Padding(
        padding: const EdgeInsets.fromLTRB(12, 0, 12, 8),
        child: BriefCard(
          item: items[i],
          isStack: section == 1,
          isFollowed: strings(widget.prefs['follows']).contains(items[i]['technology']),
          saved: saved.any((s) => s['id'] == items[i]['id']),
          onSave: () => bookmark(items[i]),
          onShare: () => shareBrief(items[i]),
          onSource: () => openSource(items[i]),
        ),
      ),
    );
  }

  Widget empty(String message, VoidCallback action) => Center(
    child: Padding(
      padding: const EdgeInsets.all(30),
      child: Column(
        mainAxisSize: MainAxisSize.min,
        children: [
          const Icon(Icons.article_outlined, size: 46, color: clay),
          const SizedBox(height: 15),
          Text(message, textAlign: TextAlign.center),
          const SizedBox(height: 15),
          TextButton(onPressed: action, child: const Text('Refresh')),
        ],
      ),
    ),
  );
  Future<void> filterView() async {
    if (section == 1) {
      final followed = strings(widget.prefs['follows']);
      final selected = stackView.toSet();
      var search = '';
      final result = await showModalBottomSheet<Set<String>>(
        context: context,
        isScrollControlled: true,
        showDragHandle: true,
        builder: (sheetContext) => StatefulBuilder(
          builder: (sheetContext, setSheet) => SafeArea(
            child: SizedBox(
              height: MediaQuery.sizeOf(sheetContext).height * .72,
              child: Padding(
                padding: const EdgeInsets.fromLTRB(20, 0, 20, 20),
                child: Column(
                  crossAxisAlignment: CrossAxisAlignment.start,
                  children: [
                    const Text('Filter your stack', style: TextStyle(fontFamily: 'serif', fontSize: 25)),
                    const Text('Show selected technologies for now. Your followed stack stays the same.', style: TextStyle(color: muted)),
                    const SizedBox(height: 12),
                    TextField(
                      decoration: const InputDecoration(prefixIcon: Icon(Icons.search), hintText: 'Search followed technologies'),
                      onChanged: (value) => setSheet(() { search = value.toLowerCase(); }),
                    ),
                    Expanded(
                      child: followed.isEmpty
                          ? const Center(child: Text('No technologies followed. Add them in Settings.'))
                          : ListView(
                              children: followed.where((value) => value.toLowerCase().contains(search)).map((value) =>
                                CheckboxListTile(
                                  title: Text(value),
                                  value: selected.contains(value),
                                  activeColor: clay,
                                  onChanged: (_) => setSheet(() {
                                    if (selected.contains(value)) {
                                      selected.remove(value);
                                    } else {
                                      selected.add(value);
                                    }
                                  }),
                                ),
                              ).toList(),
                            ),
                    ),
                    TextButton(
                      onPressed: () => setSheet(() { selected.clear(); }),
                      child: const Text('Show all followed'),
                    ),
                    SizedBox(
                      width: double.infinity,
                      child: FilledButton(
                        onPressed: () => Navigator.pop(sheetContext, Set<String>.from(selected)),
                        child: const Text('Show updates'),
                      ),
                    ),
                  ],
                ),
              ),
            ),
          ),
        ),
      );
      if (result != null && mounted) {
        setState(() { stackView.clear(); stackView.addAll(result); });
        refresh();
      }
      return;
    }

    var mode = technologyFilters[section].isNotEmpty ? 'technology' : 'topic';
    var search = '';
    final selected = await showModalBottomSheet<List<String>>(
      context: context,
      isScrollControlled: true,
      showDragHandle: true,
      builder: (sheetContext) => StatefulBuilder(
        builder: (sheetContext, setSheet) {
          final options = strings(widget.catalog[mode == 'topic' ? 'topics' : 'technologies'])
              .where((value) => value.toLowerCase().contains(search)).toList();
          return SafeArea(
            child: SizedBox(
              height: MediaQuery.sizeOf(sheetContext).height * .72,
              child: Padding(
                padding: const EdgeInsets.fromLTRB(20, 0, 20, 20),
                child: Column(
                  crossAxisAlignment: CrossAxisAlignment.start,
                  children: [
                    Text('Filter ${sections[section]}', style: const TextStyle(fontFamily: 'serif', fontSize: 25)),
                    const Text('Explore for now. Your followed interests stay the same.', style: TextStyle(color: muted)),
                    const SizedBox(height: 12),
                    SegmentedButton<String>(
                      segments: const [ButtonSegment(value: 'topic', label: Text('Topics')), ButtonSegment(value: 'technology', label: Text('Technologies'))],
                      selected: {mode},
                      showSelectedIcon: false,
                      onSelectionChanged: (value) => setSheet(() { mode = value.first; }),
                    ),
                    const SizedBox(height: 12),
                    TextField(
                      decoration: const InputDecoration(prefixIcon: Icon(Icons.search), hintText: 'Search filters'),
                      onChanged: (value) => setSheet(() { search = value.toLowerCase(); }),
                    ),
                    Expanded(
                      child: ListView(
                        children: [
                          ListTile(title: const Text('All updates'), leading: const Icon(Icons.grid_view, color: clay), onTap: () => Navigator.pop(sheetContext, ['', ''])),
                          ...options.map((value) => ListTile(
                            title: Text(value),
                            leading: Icon(iconFor(value), color: clay),
                            onTap: () => Navigator.pop(sheetContext, [mode, value]),
                          )),
                        ],
                      ),
                    ),
                  ],
                ),
              ),
            ),
          );
        },
      ),
    );
    if (selected != null && mounted) {
      setState(() {
        topicFilters[section] = selected[0] == 'topic' ? selected[1] : '';
        technologyFilters[section] = selected[0] == 'technology' ? selected[1] : '';
      });
      refresh();
    }
  }

  Widget storyRow(Map<String, dynamic> item, VoidCallback tap) => InkWell(
    onTap: tap,
    child: Container(
      padding: const EdgeInsets.symmetric(horizontal: 18, vertical: 13),
      decoration: const BoxDecoration(
        border: Border(bottom: BorderSide(color: line)),
      ),
      child: Row(
        crossAxisAlignment: CrossAxisAlignment.start,
        children: [
          ClipRRect(
            borderRadius: BorderRadius.circular(9),
            child: SizedBox(
              width: 78,
              height: 86,
              child: briefingImage(item),
            ),
          ),
          const SizedBox(width: 12),
          Expanded(
            child: Column(
              crossAxisAlignment: CrossAxisAlignment.start,
              children: [
                Text(
                  item['technology']?.toString() ?? '',
                  style: const TextStyle(color: clay, fontSize: 12),
                ),
                Text(
                  item['title']?.toString() ?? '',
                  maxLines: 2,
                  overflow: TextOverflow.ellipsis,
                  style: const TextStyle(
                    fontFamily: 'serif',
                    fontWeight: FontWeight.w600,
                    fontSize: 17,
                    height: 1.1,
                  ),
                ),
                const SizedBox(height: 4),
                Text(
                  item['summary']?.toString() ?? '',
                  maxLines: 2,
                  overflow: TextOverflow.ellipsis,
                  style: const TextStyle(fontSize: 12, color: muted),
                ),
                if (item['fictional'] == true)
                  const Text(
                    'FICTIONAL SAMPLE',
                    style: TextStyle(color: clay, fontSize: 10),
                  ),
              ],
            ),
          ),
          IconButton(
            tooltip: 'Save',
            onPressed: () => bookmark(item),
            icon: Icon(
              saved.any((s) => s['id'] == item['id'])
                  ? Icons.bookmark
                  : Icons.bookmark_outline,
              size: 21,
            ),
          ),
        ],
      ),
    ),
  );
  Widget explore() => ListView(
    padding: const EdgeInsets.fromLTRB(18, 8, 18, 18),
    children: [
      const SizedBox(height: 14),
      const Text(
        'Follow your curiosity.',
        style: TextStyle(fontFamily: 'serif', fontSize: 28),
      ),
      const Text(
        'Explore topics, technologies and ideas shaping what is next in tech.',
        style: TextStyle(color: muted),
      ),
      const SizedBox(height: 17),
      TextField(
        controller: searchController,
        onChanged: search,
        decoration: InputDecoration(
          prefixIcon: const Icon(Icons.search),
          hintText: 'Search stories or technologies',
          filled: true,
          fillColor: Colors.white,
          border: OutlineInputBorder(borderRadius: BorderRadius.circular(12)),
        ),
      ),
      const SizedBox(height: 14),
      if (query.isNotEmpty) ...[
        Text(
          '${searchResults.length} results',
          style: const TextStyle(color: muted),
        ),
        for (final item in searchResults)
          storyRow(
            item,
            () => showDialog<void>(
              context: context,
              builder: (_) => AlertDialog(
                title: Text(item['title']?.toString() ?? ''),
                content: Text(item['summary']?.toString() ?? ''),
                actions: [
                  TextButton(
                    onPressed: () => Navigator.pop(context),
                    child: const Text('Close'),
                  ),
                  if (item['source_url'] != null)
                    TextButton(
                      onPressed: () => openSource(item),
                      child: const Text('Read source'),
                    ),
                ],
              ),
            ),
          ),
      ] else ...[
        GridView.count(
          shrinkWrap: true,
          physics: const NeverScrollableScrollPhysics(),
          crossAxisCount: 2,
          childAspectRatio: 1.62,
          mainAxisSpacing: 6,
          crossAxisSpacing: 6,
          children: const [
            ['AI', 'Tools, models and real-world use'],
            ['Cloud', 'Infrastructure, platforms and scale'],
            ['Security', 'Threats, defense and trust'],
            ['Developer tools', 'Build, ship and improve workflows'],
            ['Data', 'Databases and pipelines'],
            ['Reliability', 'Observability and operations'],
          ].map((topic) {
                final item = topic[0];
                return InkWell(
                  onTap: () {
                    searchController.text = item;
                    search(item);
                  },
                  child: Container(
                    padding: const EdgeInsets.all(12),
                    decoration: BoxDecoration(
                      color: const Color(0xFFFFFDFA),
                      border: Border.all(color: const Color(0xFFEDDCD1)),
                      borderRadius: BorderRadius.circular(9),
                    ),
                    child: Row(
                      children: [
                        Icon(iconFor(item), color: clay, size: 27),
                        const SizedBox(width: 8),
                        Expanded(
                          child: Column(
                            mainAxisAlignment: MainAxisAlignment.center,
                            crossAxisAlignment: CrossAxisAlignment.start,
                            children: [
                              Text(item, maxLines: 2, style: const TextStyle(fontFamily: 'serif', fontSize: 15, fontWeight: FontWeight.w700)),
                              const SizedBox(height: 3),
                              Text(topic[1], maxLines: 3, overflow: TextOverflow.ellipsis, style: const TextStyle(fontSize: 11, color: muted, height: 1.2)),
                            ],
                          ),
                        ),
                      ],
                    ),
                  ),
                );
              }).toList(),
        ),
        const SizedBox(height: 18),
        Row(
          children: [
            const Expanded(child: Text('Your Stack', style: TextStyle(fontFamily: 'serif', fontSize: 24))),
            TextButton(
              onPressed: () => Navigator.push(
                context,
                MaterialPageRoute(builder: (_) => Settings(
                  api: widget.api,
                  prefs: widget.prefs,
                  catalog: widget.catalog,
                  onReset: widget.onReset,
                )),
              ).then((_) => refresh()),
              child: const Text('Manage in Settings', style: TextStyle(color: clay, fontSize: 12)),
            ),
          ],
        ),
        Text('${strings(widget.prefs['follows']).length} technologies followed', style: const TextStyle(fontSize: 12, color: muted)),
        const SizedBox(height: 12),
        Wrap(
          spacing: 7,
          runSpacing: 7,
          children: strings(widget.prefs['follows']).map((item) => Chip(
            label: Text(item, style: const TextStyle(fontSize: 12, color: clay)),
            backgroundColor: const Color(0xFFFFF7F2),
            side: const BorderSide(color: line),
          )).toList(),
        ),
      ],
    ],
  );
  String healthTime(dynamic value) {
    final date = DateTime.tryParse(value?.toString() ?? '')?.toLocal();
    if (date == null) return 'Never';
    String two(int n) => n.toString().padLeft(2, '0');
    return '${two(date.day)}/${two(date.month)}/${date.year}, ${two(date.hour)}:${two(date.minute)}';
  }

  Widget healthScreen() {
    final incidents = records(health?['incidents']);
    final providers = records(health?['providers']);
    final offline = health?['offline'] == true;
    final complete = health?['complete'] == true;
    return RefreshIndicator(
      onRefresh: loadHealth,
      child: ListView(
        padding: const EdgeInsets.fromLTRB(20, 12, 20, 30),
        children: [
          const Text('OFFICIAL SERVICE STATUS', style: TextStyle(color: clay, fontSize: 10, fontWeight: FontWeight.bold, letterSpacing: 2)),
          const SizedBox(height: 5),
          const Text('Service health', style: TextStyle(fontFamily: 'serif', fontSize: 34, color: ink, height: 1.08)),
          const SizedBox(height: 8),
          const Text('Incidents reported by the providers we monitor. Check the official status page before acting.', style: TextStyle(color: muted, fontSize: 13, height: 1.4)),
          const SizedBox(height: 18),
          if (healthError != null) Text(healthError!, style: const TextStyle(color: clay)),
          Container(
            padding: const EdgeInsets.all(16),
            decoration: BoxDecoration(
              color: incidents.isNotEmpty ? const Color(0xFFFFF2EB) : const Color(0xFFF2F8F2),
              border: Border.all(color: incidents.isNotEmpty ? const Color(0xFFE9BBAA) : const Color(0xFFD2E8D8)),
              borderRadius: BorderRadius.circular(14),
            ),
            child: Row(
              children: [
                const Icon(Icons.monitor_heart_outlined, size: 29, color: clay),
                const SizedBox(width: 12),
                Expanded(child: Column(
                  crossAxisAlignment: CrossAxisAlignment.start,
                  children: [
                    Text(offline ? 'Live status unavailable offline' : incidents.isNotEmpty ? '${incidents.length} active ${incidents.length == 1 ? 'issue' : 'issues'} reported' : complete ? 'No active issues reported' : 'Status coverage incomplete', style: const TextStyle(fontSize: 14, fontWeight: FontWeight.w700)),
                    const SizedBox(height: 3),
                    const Text('From monitored official provider pages.', style: TextStyle(color: muted, fontSize: 12)),
                  ],
                )),
              ],
            ),
          ),
          if (health != null && !offline) ...[
            const SizedBox(height: 8),
            Text('Checked ${healthTime(health?['checked_at'])} · refreshes about every 3 minutes', style: const TextStyle(fontSize: 11, color: muted)),
            Align(
              alignment: Alignment.centerRight,
              child: OutlinedButton(onPressed: loadHealth, style: OutlinedButton.styleFrom(foregroundColor: clay, side: const BorderSide(color: line)), child: const Text('Refresh', style: TextStyle(fontSize: 12))),
            ),
            if (incidents.isNotEmpty) ...[
              const SizedBox(height: 16),
              const Text('Active issues', style: TextStyle(fontFamily: 'serif', fontSize: 22)),
              const SizedBox(height: 10),
            ],
            ...incidents.map((incident) => Container(
              margin: const EdgeInsets.only(bottom: 9),
              padding: const EdgeInsets.all(14),
              decoration: BoxDecoration(
                color: Colors.white,
                border: Border.all(color: line),
                borderRadius: BorderRadius.circular(13),
              ),
              child: Column(crossAxisAlignment: CrossAxisAlignment.start, children: [
                Row(children: [
                  Expanded(child: Text('${incident['provider']}', style: const TextStyle(color: clay, fontSize: 11, fontWeight: FontWeight.w700))),
                  Container(
                    padding: const EdgeInsets.symmetric(horizontal: 8, vertical: 4),
                    decoration: BoxDecoration(color: const Color(0xFFFAE6E1), borderRadius: BorderRadius.circular(12)),
                    child: Text('${incident['status']}', style: const TextStyle(color: Color(0xFFA42E1B), fontSize: 10, fontWeight: FontWeight.w700)),
                  ),
                ]),
                const SizedBox(height: 8),
                Text('${incident['title']}', style: const TextStyle(fontFamily: 'serif', fontSize: 19, height: 1.12)),
                if ('${incident['summary'] ?? ''}'.isNotEmpty) ...[
                  const SizedBox(height: 7),
                  Text('${incident['summary']}', style: const TextStyle(fontSize: 12, color: Color(0xFF534A45), height: 1.4)),
                ],
                const SizedBox(height: 9),
                const Divider(height: 1, color: Color(0xFFF0E9E2)),
                const SizedBox(height: 9),
                Text('Updated ${healthTime(incident['updated_at'])} · ${incident['impact']} impact', style: const TextStyle(fontSize: 11, color: muted)),
                const SizedBox(height: 10),
                InkWell(
                  onTap: () => openSource({'source_url': incident['url']}),
                  child: const Text('View official status ↗', style: TextStyle(color: clay, fontSize: 12, fontWeight: FontWeight.w700)),
                ),
              ]),
            )),
            const SizedBox(height: 13),
            Text('Monitored providers (${providers.length})', style: const TextStyle(fontFamily: 'serif', fontSize: 22)),
            const SizedBox(height: 10),
            ...providers.map((provider) => Container(
              margin: const EdgeInsets.only(bottom: 9),
              decoration: BoxDecoration(color: Colors.white, border: Border.all(color: line), borderRadius: BorderRadius.circular(13)),
              child: ListTile(
                title: Text('${provider['name']}', style: const TextStyle(fontSize: 14, fontWeight: FontWeight.w700)),
                subtitle: Text('${provider['description']}', style: const TextStyle(fontSize: 11, color: muted)),
                trailing: Text(provider['available'] != true ? 'Unavailable' : provider['indicator'] == 'none' ? 'Operational' : 'Affected',
                    style: TextStyle(fontSize: 10, fontWeight: FontWeight.w700, color: provider['indicator'] == 'none' ? const Color(0xFF276344) : clay)),
                onTap: () => openSource({'source_url': provider['url']}),
              ),
            )),
            const SizedBox(height: 8),
            const Text('Provider status is public and may not reflect your account, region, or individual request. This screen is separate from TechWatch source-fetch health.', style: TextStyle(fontSize: 11, color: muted, height: 1.4)),
          ],
        ],
      ),
    );
  }

  Widget savedScreen() => Column(
    children: [
      Padding(
        padding: const EdgeInsets.fromLTRB(18, 13, 18, 12),
        child: Row(
          children: [
            const Text(
              'Saved briefings',
              style: TextStyle(fontFamily: 'serif', fontSize: 27),
            ),
            const Spacer(),
            IconButton(onPressed: loadSaved, icon: const Icon(Icons.refresh)),
          ],
        ),
      ),
      Expanded(
        child: saved.isEmpty
            ? empty('Save a briefing to read it here.', loadSaved)
            : ListView(
                children: saved
                    .map(
                      (item) => storyRow(
                        item,
                        () => showDialog<void>(
                          context: context,
                          builder: (_) => AlertDialog(
                            title: Text(item['title']?.toString() ?? ''),
                            content: Text(item['summary']?.toString() ?? ''),
                            actions: [
                              TextButton(
                                onPressed: () => Navigator.pop(context),
                                child: const Text('Close'),
                              ),
                              if (item['source_url'] != null)
                                TextButton(
                                  onPressed: () => openSource(item),
                                  child: const Text('Source'),
                                ),
                            ],
                          ),
                        ),
                      ),
                    )
                    .toList(),
              ),
      ),
    ],
  );
}

class EditorialPager extends StatefulWidget {
  const EditorialPager({
    super.key,
    required this.items,
    required this.initialIndex,
    required this.itemBuilder,
    required this.onPageChanged,
    required this.reducedMotion,
  });

  final List<Map<String, dynamic>> items;
  final int initialIndex;
  final Widget Function(int) itemBuilder;
  final ValueChanged<int> onPageChanged;
  final bool reducedMotion;

  @override
  State<EditorialPager> createState() => EditorialPagerState();
}

class EditorialPagerState extends State<EditorialPager>
    with SingleTickerProviderStateMixin {
  late final AnimationController motion;
  Animation<double> position = const AlwaysStoppedAnimation<double>(0);
  late int index;
  double progress = 0, viewportHeight = 1;
  bool settling = false;

  @override
  void initState() {
    super.initState();
    index = widget.initialIndex.clamp(0, widget.items.length - 1);
    motion = AnimationController(vsync: this);
    motion.addListener(() => setState(() => progress = position.value));
  }

  @override
  void didUpdateWidget(covariant EditorialPager oldWidget) {
    super.didUpdateWidget(oldWidget);
    if (!identical(oldWidget.items, widget.items)) {
      motion.stop();
      settling = false;
      progress = 0;
      index = widget.initialIndex.clamp(0, widget.items.length - 1);
    }
  }

  @override
  void dispose() {
    motion.dispose();
    super.dispose();
  }

  void jumpToPage(int value) {
    if (widget.items.isEmpty) return;
    motion.stop();
    setState(() {
      index = value.clamp(0, widget.items.length - 1);
      progress = 0;
      settling = false;
    });
    widget.onPageChanged(index);
  }

  bool get reduced =>
      widget.reducedMotion || MediaQuery.disableAnimationsOf(context);

  Future<void> settle(bool commit) async {
    if (settling || widget.items.isEmpty) return;
    final direction = progress >= 0 ? 1 : -1;
    final next = index + direction;
    commit = commit && next >= 0 && next < widget.items.length;
    if (reduced) {
      if (commit) jumpToPage(next);
      return;
    }
    settling = true;
    final start = progress;
    motion.duration = Duration(milliseconds: commit ? 310 : 220);
    position =
        Tween<double>(
          begin: start,
          end: commit ? direction.toDouble() : 0,
        ).animate(
          CurvedAnimation(
            parent: motion,
            curve: commit ? Curves.easeOutCubic : Curves.easeOutBack,
          ),
        );
    try {
      await motion.forward(from: 0).orCancel;
    } catch (_) {
      return;
    }
    if (!mounted) return;
    setState(() {
      if (commit) index = next;
      progress = 0;
      settling = false;
    });
    if (commit) widget.onPageChanged(index);
  }

  void step(int direction) {
    if (settling ||
        index + direction < 0 ||
        index + direction >= widget.items.length) {
      return;
    }
    if (reduced) {
      jumpToPage(index + direction);
    } else {
      setState(() => progress = direction * .04);
      settle(true);
    }
  }

  @override
  Widget build(BuildContext context) => LayoutBuilder(
    builder: (context, size) {
      viewportHeight = size.maxHeight;
      final direction = progress >= 0 ? 1 : -1;
      final next = index + direction;
      final amount = progress.abs().clamp(0.0, 1.0);
      final showNext = amount > 0 && next >= 0 && next < widget.items.length;
      return Semantics(
        label: 'Briefing ${index + 1} of ${widget.items.length}',
        onIncrease: index < widget.items.length - 1 ? () => step(1) : null,
        onDecrease: index > 0 ? () => step(-1) : null,
        child: GestureDetector(
          behavior: HitTestBehavior.opaque,
          onVerticalDragStart: (_) {
            if (settling) return;
            motion.stop();
            setState(() => progress = 0);
          },
          onVerticalDragUpdate: (details) {
            if (settling) return;
            final nextProgress =
                (progress - details.primaryDelta! / viewportHeight).clamp(
                  -.88,
                  .88,
                );
            if (reduced) {
              progress = nextProgress;
            } else {
              setState(() => progress = nextProgress);
            }
          },
          onVerticalDragEnd: (details) {
            if (settling) return;
            final velocity = -(details.primaryVelocity ?? 0) / viewportHeight;
            final commit =
                progress.abs() > .18 ||
                (progress.abs() > .04 &&
                    velocity.abs() > .7 &&
                    velocity.sign == progress.sign);
            settle(commit);
          },
          onVerticalDragCancel: () {
            if (!settling) settle(false);
          },
          child: ClipRect(
            child: Stack(
              fit: StackFit.expand,
              children: [
                if (showNext)
                  IgnorePointer(
                    child: ExcludeSemantics(
                      child: Transform.translate(
                        offset: Offset(
                          0,
                          direction * (1 - amount) * viewportHeight * .17,
                        ),
                        child: Transform.scale(
                          scale: .965 + amount * .035,
                          child: Opacity(
                            opacity: .75 + amount * .25,
                            child: widget.itemBuilder(next),
                          ),
                        ),
                      ),
                    ),
                  ),
                Transform.translate(
                  offset: Offset(0, -progress * viewportHeight * .76),
                  child: Transform.rotate(
                    angle: -progress * .01,
                    child: Transform.scale(
                      scale: 1 - amount * .045,
                      child: widget.itemBuilder(index),
                    ),
                  ),
                ),
              ],
            ),
          ),
        ),
      );
    },
  );
}

class Settings extends StatefulWidget {
  const Settings({
    super.key,
    required this.api,
    required this.prefs,
    required this.catalog,
    required this.onReset,
  });
  final TechWatchApi api;
  final Map<String, dynamic> prefs;
  final Map<String, dynamic> catalog;
  final VoidCallback onReset;
  @override
  State<Settings> createState() => _SettingsState();
}

class _SettingsState extends State<Settings> {
  bool deleting = false;
  Future<void> editTopics() async {
    final selected = strings(widget.prefs['topics']).toSet();
    final result = await showModalBottomSheet<Set<String>>(
      context: context,
      isScrollControlled: true,
      showDragHandle: true,
      builder: (sheetContext) => StatefulBuilder(
        builder: (sheetContext, setSheet) => SafeArea(
          child: SizedBox(
            height: MediaQuery.sizeOf(sheetContext).height * .68,
            child: Padding(
              padding: const EdgeInsets.fromLTRB(20, 0, 20, 20),
              child: Column(
                crossAxisAlignment: CrossAxisAlignment.start,
                children: [
                  const Text('Followed topics', style: TextStyle(fontFamily: 'serif', fontSize: 25)),
                  const Text('These choices shape your default Feed.', style: TextStyle(color: muted)),
                  Expanded(
                    child: ListView(
                      children: strings(widget.catalog['topics']).map((value) => CheckboxListTile(
                        title: Text(value),
                        value: selected.contains(value),
                        activeColor: clay,
                        onChanged: (_) => setSheet(() {
                          if (selected.contains(value)) {
                            selected.remove(value);
                          } else {
                            selected.add(value);
                          }
                        }),
                      )).toList(),
                    ),
                  ),
                  SizedBox(
                    width: double.infinity,
                    child: FilledButton(
                      onPressed: () => Navigator.pop(sheetContext, Set<String>.from(selected)),
                      child: const Text('Save followed topics'),
                    ),
                  ),
                ],
              ),
            ),
          ),
        ),
      ),
    );
    if (result == null) return;
    try {
      final update = <String, dynamic>{...widget.prefs, 'topics': result.toList()};
      final value = Map<String, dynamic>.from(
        await widget.api.request('/v1/preferences', method: 'PUT', body: update) as Map,
      );
      await widget.api.storage.setString('preferences', jsonEncode(value));
      widget.prefs.addAll(value);
      if (mounted) setState(() {});
    } catch (_) {
      if (mounted) {
        ScaffoldMessenger.of(context).showSnackBar(
          const SnackBar(content: Text('Could not save followed topics. Try again.')),
        );
      }
    }
  }

  Future<void> deleteData() async {
    final confirmed = await showDialog<bool>(
      context: context,
      builder: (context) => AlertDialog(
        title: const Text('Delete my data?'),
        content: const Text(
          'This removes your selected interests and saved briefings from the server and resets this app installation.',
        ),
        actions: [
          TextButton(
            onPressed: () => Navigator.pop(context, false),
            child: const Text('Cancel'),
          ),
          TextButton(
            onPressed: () => Navigator.pop(context, true),
            child: const Text('Delete', style: TextStyle(color: clay)),
          ),
        ],
      ),
    );
    if (confirmed != true) return;
    setState(() => deleting = true);
    try {
      await widget.api.deleteMyData();
      if (mounted) {
        Navigator.pop(context);
        widget.onReset();
      }
    } catch (_) {
      if (mounted) {
        ScaffoldMessenger.of(context).showSnackBar(
          const SnackBar(
            content: Text('Deletion failed. Check connection and retry.'),
          ),
        );
      }
    } finally {
      if (mounted) setState(() => deleting = false);
    }
  }

  @override
  Widget build(BuildContext context) => Scaffold(
    appBar: AppBar(
      title: const Text(
        'Settings',
        style: TextStyle(fontFamily: 'serif', fontSize: 25),
      ),
    ),
    body: ListView(
      children: [
        const Padding(
          padding: EdgeInsets.fromLTRB(18, 18, 18, 10),
          child: Brand(width: 185),
        ),
        const ListTile(
          title: Text('TechWatch'),
          subtitle: Text('Practical technical briefings for builders.'),
        ),
        const Divider(),
        ListTile(
          leading: const Icon(Icons.tune, color: clay),
          title: const Text('Followed topics'),
          subtitle: Text('${strings(widget.prefs['topics']).length} topics followed'),
          trailing: const Icon(Icons.chevron_right),
          onTap: editTopics,
        ),
        ListTile(
          leading: const Icon(Icons.layers_outlined, color: clay),
          title: const Text('Your stack'),
          subtitle: Text(
            '${strings(widget.prefs['follows']).length} technologies followed',
          ),
          trailing: const Icon(Icons.chevron_right),
          onTap: () async {
            final updated = await Navigator.push<bool>(
              context,
              MaterialPageRoute(
                builder: (_) => StackEditor(
                  api: widget.api,
                  prefs: widget.prefs,
                  catalog: widget.catalog,
                ),
              ),
            );
            if (updated == true && mounted) setState(() {});
          },
        ),
        ListTile(
          leading: const Icon(Icons.notifications_none, color: clay),
          title: const Text('Alerts'),
          subtitle: const Text('In-app updates only. No device notifications.'),
        ),
        ListTile(
          leading: const Icon(Icons.monitor_heart_outlined, color: clay),
          title: const Text('Source health'),
          subtitle: const Text('Official feed availability and last checks'),
          trailing: const Icon(Icons.chevron_right),
          onTap: () => Navigator.push(
            context,
            MaterialPageRoute(builder: (_) => SourceHealth(api: widget.api)),
          ),
        ),
        const Divider(),
        ListTile(
          leading: const Icon(Icons.privacy_tip_outlined, color: clay),
          title: const Text('Privacy policy'),
          trailing: const Icon(Icons.open_in_new, size: 17),
          onTap: () => launchUrl(
            Uri.parse('$apiBase/privacy'),
            mode: LaunchMode.externalApplication,
          ),
        ),
        ListTile(
          leading: const Icon(Icons.delete_outline, color: clay),
          title: const Text('Delete my data'),
          subtitle: const Text(
            'Remove preferences and saved briefings from this installation',
          ),
          onTap: deleting ? null : deleteData,
        ),
        const Padding(
          padding: EdgeInsets.all(18),
          child: Text(
            'Briefings are summaries of public sources. Open the official source to verify details before acting. Fictional examples are clearly marked.',
            style: TextStyle(color: muted, fontSize: 12),
          ),
        ),
      ],
    ),
  );
}

class StackEditor extends StatefulWidget {
  const StackEditor({
    super.key,
    required this.api,
    required this.prefs,
    required this.catalog,
  });
  final TechWatchApi api;
  final Map<String, dynamic> prefs, catalog;
  @override
  State<StackEditor> createState() => _StackEditorState();
}

class _StackEditorState extends State<StackEditor> {
  late final selected = strings(widget.prefs['follows']).toSet();
  String search = '';
  bool saving = false;
  Future<void> save() async {
    if (saving) return;
    setState(() => saving = true);
    try {
      final update = <String, dynamic>{
        ...widget.prefs,
        'follows': selected.toList(),
      };
      final value = Map<String, dynamic>.from(
        await widget.api.request('/v1/preferences', method: 'PUT', body: update)
            as Map,
      );
      await widget.api.storage.setString('preferences', jsonEncode(value));
      widget.prefs.addAll(value);
      if (mounted) Navigator.pop(context, true);
    } catch (_) {
      if (mounted) {
        ScaffoldMessenger.of(context).showSnackBar(
          const SnackBar(
            content: Text('Could not save your stack. Try again.'),
          ),
        );
      }
    } finally {
      if (mounted) setState(() => saving = false);
    }
  }

  @override
  Widget build(BuildContext context) {
    final options = strings(widget.catalog['technologies'])
        .where((item) => item.toLowerCase().contains(search.toLowerCase()))
        .toList();
    return Scaffold(
      appBar: AppBar(
        title: const Text(
          'Follow your stack',
          style: TextStyle(fontFamily: 'serif', fontSize: 24),
        ),
      ),
      body: SafeArea(
        child: Padding(
          padding: const EdgeInsets.all(18),
          child: Column(
            crossAxisAlignment: CrossAxisAlignment.start,
            children: [
              const Text(
                'Select the technologies you use or evaluate.',
                style: TextStyle(color: muted),
              ),
              const SizedBox(height: 12),
              TextField(
                onChanged: (value) => setState(() => search = value),
                decoration: InputDecoration(
                  prefixIcon: const Icon(Icons.search),
                  hintText: 'Search technologies',
                  filled: true,
                  fillColor: Colors.white,
                  border: OutlineInputBorder(
                    borderRadius: BorderRadius.circular(12),
                  ),
                ),
              ),
              const SizedBox(height: 12),
              Expanded(
                child: GridView.builder(
                  itemCount: options.length,
                  gridDelegate: const SliverGridDelegateWithFixedCrossAxisCount(
                    crossAxisCount: 2,
                    crossAxisSpacing: 9,
                    mainAxisSpacing: 9,
                    childAspectRatio: 1.65,
                  ),
                  itemBuilder: (_, i) => ChoiceTile(
                    label: options[i],
                    selected: selected.contains(options[i]),
                    tap: () => setState(
                      () => selected.contains(options[i])
                          ? selected.remove(options[i])
                          : selected.add(options[i]),
                    ),
                  ),
                ),
              ),
              const SizedBox(height: 10),
              ActionButton(
                'Save ${selected.length} technologies',
                saving ? null : save,
                icon: Icons.check,
              ),
            ],
          ),
        ),
      ),
    );
  }
}

class SourceHealth extends StatefulWidget {
  const SourceHealth({super.key, required this.api});
  final TechWatchApi api;
  @override
  State<SourceHealth> createState() => _SourceHealthState();
}

class _SourceHealthState extends State<SourceHealth> {
  List<Map<String, dynamic>> sources = [];
  bool loading = true;
  String? error;
  @override
  void initState() {
    super.initState();
    load();
  }

  Future<void> load() async {
    setState(() {
      loading = true;
      error = null;
    });
    try {
      final data = await widget.api.getMap('/v1/source-health');
      if (mounted) {
        setState(() {
          sources = records(data['items']);
          loading = false;
        });
      }
    } catch (_) {
      if (mounted) {
        setState(() {
          loading = false;
          error = 'Could not load source health.';
        });
      }
    }
  }

  @override
  Widget build(BuildContext context) => Scaffold(
    appBar: AppBar(
      title: const Text(
        'Source health',
        style: TextStyle(fontFamily: 'serif', fontSize: 25),
      ),
    ),
    body: loading
        ? const Center(child: CircularProgressIndicator(color: clay))
        : error != null
        ? Center(
            child: TextButton(onPressed: load, child: Text('$error Retry')),
          )
        : RefreshIndicator(
            onRefresh: load,
            child: ListView(
              children: [
                const Padding(
                  padding: EdgeInsets.all(18),
                  child: Text(
                    'Availability of curated official sources. A healthy source does not guarantee every update is published.',
                    style: TextStyle(color: muted),
                  ),
                ),
                for (final source in sources)
                  ListTile(
                    leading: techMark(source['technology']?.toString() ?? ''),
                    title: Text(source['technology']?.toString() ?? 'Source'),
                    subtitle: Text(
                      source['url']?.toString() ?? '',
                      maxLines: 1,
                      overflow: TextOverflow.ellipsis,
                    ),
                    trailing: Text(
                      source['status']?.toString() ?? 'unknown',
                      style: TextStyle(
                        color: source['status'] == 'healthy'
                            ? const Color(0xFF2B7B59)
                            : clay,
                        fontSize: 12,
                      ),
                    ),
                  ),
              ],
            ),
          ),
  );
}
