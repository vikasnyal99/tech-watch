import 'dart:convert';
import 'dart:async';

import 'package:flutter/material.dart';
import 'package:flutter/services.dart';
import 'package:share_plus/share_plus.dart';
import 'package:shared_preferences/shared_preferences.dart';
import 'package:url_launcher/url_launcher.dart';

import 'api.dart';
import 'reminder.dart';

part 'brief_card.dart';
part 'morning_brief.dart';

/// The public website that shared stories open.
const shareBase = String.fromEnvironment(
  'SHARE_BASE_URL',
  defaultValue: 'https://techwatch.vediho.com',
);

String storyDate(BuildContext context, Map<String, dynamic> item) {
  final date = DateTime.tryParse(
    (item['published_at']?.toString() ?? '').split('T').first,
  );
  return date == null
      ? ''
      : MaterialLocalizations.of(context).formatShortDate(date);
}

const ink = Color(0xFF241813),
    muted = Color(0xFF6C6661),
    clay = Color(0xFFB74420);
const cream = Color(0xFFFCF9F4),
    line = Color(0xFFE7DED5),
    soft = Color(0xFFF7EFE7);

const stackGroups = <String, List<String>>{
  'Languages & runtimes': [
    'Python',
    'TypeScript',
    'PHP',
    'Node.js',
    'Go',
    'Java',
    'Rust',
    'Ruby',
    '.NET',
    'Kotlin',
    'Swift',
    'Bun',
    'Deno',
  ],
  'Platforms & cloud': [
    'Kubernetes',
    'AWS',
    'Google Cloud',
    'Azure',
    'Cloudflare',
    'Akamai',
    'HashiCorp',
    'Terraform',
    'Docker',
    'Linux',
    'NGINX',
    'Apache HTTP Server',
    'OpenSSL',
    'containerd',
    'Vercel',
    'Supabase',
  ],
  'AI providers & APIs': [
    'OpenAI',
    'Anthropic',
    'AI models',
    'Mistral',
    'DeepSeek',
    'xAI',
    'Hugging Face',
    'NVIDIA',
    'PyTorch',
    'Ollama',
    'Model Context Protocol',
  ],
  'Frameworks & libraries': [
    'React',
    'Django',
    'FastAPI',
    'Spring',
    'Angular',
    'Next.js',
    'Vue',
    'Laravel',
  ],
  'Databases & streaming': [
    'PostgreSQL',
    'Redis',
    'Elasticsearch',
    'MySQL',
    'MongoDB',
    'Kafka',
  ],
  'Developer tools': ['GitHub', 'Cursor'],
  'Observability': ['Grafana'],
};

/// Draws the same 24-unit line artwork as web/icons.svg.
class WebIcon extends StatelessWidget {
  const WebIcon(this.name, {super.key, this.size = 22, required this.color});
  final String name;
  final double size;
  final Color color;
  @override
  Widget build(BuildContext context) => CustomPaint(
    size: Size.square(size),
    painter: _WebIconPainter(name, color),
  );
}

class _WebIconPainter extends CustomPainter {
  _WebIconPainter(this.name, this.color);
  final String name;
  final Color color;
  @override
  void paint(Canvas canvas, Size size) {
    canvas.scale(size.width / 24, size.height / 24);
    final p = Paint()
      ..color = color
      ..style = PaintingStyle.stroke
      ..strokeWidth = 1.8
      ..strokeCap = StrokeCap.round
      ..strokeJoin = StrokeJoin.round;
    void path(List<Offset> points, {bool close = false}) {
      final shape = Path()..moveTo(points.first.dx, points.first.dy);
      for (final point in points.skip(1)) {
        shape.lineTo(point.dx, point.dy);
      }
      if (close) shape.close();
      canvas.drawPath(shape, p);
    }

    switch (name) {
      case 'briefs':
        path([
          const Offset(6, 3),
          const Offset(15, 3),
          const Offset(18, 6),
          const Offset(18, 21),
          const Offset(6, 21),
        ], close: true);
        path([const Offset(15, 3), const Offset(15, 7), const Offset(19, 7)]);
        for (final y in [11.0, 15.0, 19.0]) {
          path([Offset(9, y), Offset(y == 19 ? 13 : 15, y)]);
        }
      case 'explore':
        canvas.drawCircle(const Offset(12, 12), 9, p);
        path([
          const Offset(9, 15),
          const Offset(11, 10),
          const Offset(16, 8),
          const Offset(14, 13),
        ], close: true);
      case 'health':
        canvas.drawCircle(
          const Offset(12, 12),
          10,
          Paint()
            ..color = color.withValues(alpha: .55)
            ..style = PaintingStyle.stroke
            ..strokeWidth = 1.8,
        );
        path([
          const Offset(3, 12),
          const Offset(7, 12),
          const Offset(9.5, 7),
          const Offset(14, 17),
          const Offset(16.5, 12),
          const Offset(21, 12),
        ]);
      case 'saved':
        path([
          const Offset(6, 4.5),
          const Offset(18, 4.5),
          const Offset(18, 20.5),
          const Offset(12, 17),
          const Offset(6, 20.5),
        ], close: true);
      case 'share':
        path([const Offset(12, 4), const Offset(12, 15)]);
        path([const Offset(8, 8), const Offset(12, 4), const Offset(16, 8)]);
        path([
          const Offset(5, 13),
          const Offset(5, 19),
          const Offset(19, 19),
          const Offset(19, 13),
        ]);
      case 'cards':
        for (final x in [3.0, 13.0]) {
          for (final y in [3.0, 13.0]) {
            canvas.drawRRect(
              RRect.fromRectAndRadius(
                Rect.fromLTWH(x, y, 8, 8),
                const Radius.circular(1),
              ),
              p,
            );
          }
        }
      case 'list':
        for (final y in [5.0, 12.0, 19.0]) {
          path([Offset(9, y), Offset(21, y)]);
          path([Offset(3, y), Offset(5, y)]);
        }
      case 'search':
        canvas.drawCircle(const Offset(10.8, 10.8), 6.7, p);
        path([const Offset(16, 16), const Offset(20.3, 20.3)]);
      case 'profile':
        canvas.drawCircle(const Offset(12, 12), 9, p);
        canvas.drawCircle(const Offset(12, 9), 2.6, p);
        canvas.drawPath(
          Path()
            ..moveTo(6.5, 18)
            ..cubicTo(7.3, 15.6, 9.2, 14.4, 12, 14.4)
            ..cubicTo(14.8, 14.4, 16.7, 15.6, 17.5, 18),
          p,
        );
    }
  }

  @override
  bool shouldRepaint(covariant _WebIconPainter oldDelegate) =>
      oldDelegate.name != name || oldDelegate.color != color;
}

void main() {
  WidgetsFlutterBinding.ensureInitialized();
  SystemChrome.setSystemUIOverlayStyle(
    const SystemUiOverlayStyle(
      statusBarColor: cream,
      statusBarIconBrightness: Brightness.dark,
      statusBarBrightness: Brightness.light,
      systemNavigationBarColor: cream,
      systemNavigationBarIconBrightness: Brightness.dark,
    ),
  );
  runApp(
    MaterialApp(
      title: 'TechWatch',
      debugShowCheckedModeBanner: false,
      theme: ThemeData(
        useMaterial3: true,
        bottomSheetTheme: const BottomSheetThemeData(
          dragHandleColor: Color(0xFFCFC8C2),
        ),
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
              onReset: () {
                setState(() {
                  api = null;
                  prefs = {};
                });
                load();
              },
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
    this.compact = false,
  });
  final String label;
  final bool selected;
  final VoidCallback tap;
  final bool compact;
  @override
  Widget build(BuildContext context) => InkWell(
    onTap: tap,
    borderRadius: BorderRadius.circular(12),
    child: Container(
      padding: EdgeInsets.all(compact ? 6 : 12),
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
              techMark(label, size: compact ? 20 : 25),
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
            style: TextStyle(fontSize: compact ? 12 : 13),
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
  final expandedGroups = <String>{
    'Languages & runtimes',
    'Platforms & cloud',
    'AI providers & APIs',
  };
  late final roles = strings(widget.initial['roles']).toSet();
  late final topics = strings(widget.initial['topics']).toSet();
  late final follows = strings(widget.initial['follows']).toSet();
  late final signals = strings(widget.initial['signals']).toSet();
  late String delivery = widget.initial['alert_delivery'] == 'push'
      ? 'push'
      : 'in_app';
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
      'alert_delivery': delivery,
      'onboarded': true,
    };
    try {
      final value = Map<String, dynamic>.from(
        await widget.api.request('/v1/preferences', method: 'PUT', body: data)
            as Map,
      );
      await widget.api.storage.setString('preferences', jsonEncode(value));
      if (delivery == 'push') {
        // Setup is complete either way; Settings can turn this on later.
        try {
          await BriefReminder.enable(widget.api.storage, 7);
        } catch (_) {}
      }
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
    final screenHeight = MediaQuery.sizeOf(context).height;
    final textScale = MediaQuery.textScalerOf(context).scale(1);
    final heroHeight =
        (screenHeight < 700 ? 130.0 : 170.0) +
        (textScale > 1 ? (textScale - 1) * 110 : 0);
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
                    Brand(
                      width: MediaQuery.sizeOf(context).width < 360 ? 120 : 146,
                    )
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
                      child: const Text(
                        'Skip',
                        style: TextStyle(color: muted, fontSize: 12),
                      ),
                    ),
                ],
              ),
              if (step == 0) ...[
                SizedBox(
                  height: heroHeight,
                  child: LayoutBuilder(
                    builder: (context, constraints) => Stack(
                      children: [
                        Positioned(
                          top: 0,
                          bottom: 0,
                          right: 0,
                          width: constraints.maxWidth * .54,
                          child: ExcludeSemantics(
                            child: Center(
                              child: AspectRatio(
                                aspectRatio: 2 / 3,
                                child: ShaderMask(
                                  blendMode: BlendMode.dstIn,
                                  shaderCallback: (bounds) =>
                                      const LinearGradient(
                                        colors: [
                                          Colors.transparent,
                                          Colors.white,
                                          Colors.white,
                                          Colors.transparent,
                                        ],
                                        stops: [0, .18, .86, 1],
                                      ).createShader(bounds),
                                  child: ShaderMask(
                                    blendMode: BlendMode.dstIn,
                                    shaderCallback: (bounds) =>
                                        const LinearGradient(
                                          begin: Alignment.topCenter,
                                          end: Alignment.bottomCenter,
                                          colors: [
                                            Colors.transparent,
                                            Colors.white,
                                            Colors.white,
                                            Colors.transparent,
                                          ],
                                          stops: [0, .12, .88, 1],
                                        ).createShader(bounds),
                                    child: Image.asset(
                                      'assets/images/onboarding-briefings.webp',
                                      fit: BoxFit.contain,
                                    ),
                                  ),
                                ),
                              ),
                            ),
                          ),
                        ),
                        Align(
                          alignment: Alignment.centerLeft,
                          child: SizedBox(
                            width: constraints.maxWidth * .56,
                            child: FittedBox(
                              fit: BoxFit.scaleDown,
                              alignment: Alignment.centerLeft,
                              child: SizedBox(
                                width: constraints.maxWidth * .56,
                                child: const Column(
                                  mainAxisAlignment: MainAxisAlignment.center,
                                  crossAxisAlignment: CrossAxisAlignment.start,
                                  children: [
                                    Text(
                                      'Stay ahead\nin tech.',
                                      style: TextStyle(
                                        fontFamily: 'serif',
                                        fontSize: 29,
                                        height: 1.06,
                                        color: ink,
                                      ),
                                    ),
                                    SizedBox(height: 5),
                                    Text(
                                      'Software, AI, cloud and security updates—clearly explained for your work.',
                                      style: TextStyle(
                                        fontSize: 12,
                                        color: muted,
                                        height: 1.25,
                                      ),
                                    ),
                                  ],
                                ),
                              ),
                            ),
                          ),
                        ),
                      ],
                    ),
                  ),
                ),
                const Text(
                  'What best describes your work?',
                  style: TextStyle(fontFamily: 'serif', fontSize: 20),
                ),
                const Text(
                  'Choose more than one.',
                  style: TextStyle(color: muted, fontSize: 14),
                ),
                const SizedBox(height: 8),
              ] else ...[
                SizedBox(height: step == 1 ? 10 : 25),
                if (step == 1 && textScale <= 1)
                  FittedBox(
                    fit: BoxFit.scaleDown,
                    alignment: Alignment.centerLeft,
                    child: Text(
                      'What should we watch?',
                      style: const TextStyle(
                        fontFamily: 'serif',
                        fontSize: 28,
                        color: ink,
                      ),
                    ),
                  )
                else
                  Text(
                    [
                      '',
                      'What should we watch?',
                      'Follow your stack.',
                      'Choose your Alerts',
                    ][step],
                    style: step == 1
                        ? const TextStyle(
                            fontFamily: 'serif',
                            fontSize: 28,
                            color: ink,
                          )
                        : Theme.of(context).textTheme.headlineLarge,
                  ),
                SizedBox(height: step == 1 ? 4 : 8),
                if (step == 1 && textScale <= 1)
                  FittedBox(
                    fit: BoxFit.scaleDown,
                    alignment: Alignment.centerLeft,
                    child: Text(
                      'Choose the areas relevant to your work.',
                      style: const TextStyle(
                        color: muted,
                        fontSize: 15,
                        height: 1.3,
                      ),
                    ),
                  )
                else
                  Text(
                    [
                      '',
                      'Choose the areas relevant to your work.',
                      'Follow technologies you use or want to watch.',
                      'Keep alerts useful and focused.',
                    ][step],
                    style: const TextStyle(
                      color: muted,
                      fontSize: 15,
                      height: 1.3,
                    ),
                  ),
                SizedBox(height: step == 1 ? 10 : 18),
              ],
              if (step == 2)
                Padding(
                  padding: const EdgeInsets.only(bottom: 12),
                  child: TextField(
                    onChanged: (value) => setState(() => search = value),
                    decoration: InputDecoration(
                      prefixIcon: const Icon(Icons.search),
                      hintText: 'Search technologies...',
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
                        padding: EdgeInsets.zero,
                        gridDelegate: SliverGridDelegateWithFixedCrossAxisCount(
                          crossAxisCount: 2,
                          crossAxisSpacing: 10,
                          mainAxisSpacing: step == 1 ? 8 : 10,
                          childAspectRatio: 1.52,
                          mainAxisExtent:
                              (step == 0 ? 76 : 70) * textScale.clamp(1.0, 2.0),
                        ),
                        itemBuilder: (_, i) {
                          final item = choices[i];
                          final set = step == 0
                              ? roles
                              : step == 1
                              ? topics
                              : follows;
                          return ChoiceTile(
                            compact: true,
                            label: item,
                            selected: set.contains(item),
                            tap: () => toggle(set, item),
                          );
                        },
                      ),
              ),
              const SizedBox(height: 9),
              ActionButton(
                step == 3 ? 'Open Trending' : 'Continue',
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
    final sections = stackGroups.entries
        .map(
          (entry) => MapEntry(
            entry.key,
            entry.value.where(available.contains).toList(),
          ),
        )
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
                  onTap: () => setState(
                    () => expandedGroups.contains(group.key)
                        ? expandedGroups.remove(group.key)
                        : expandedGroups.add(group.key),
                  ),
                  child: Container(
                    height: 42,
                    padding: const EdgeInsets.symmetric(horizontal: 12),
                    alignment: Alignment.center,
                    child: Row(
                      children: [
                        Expanded(
                          child: Text(
                            group.key,
                            style: const TextStyle(
                              fontSize: 14,
                              fontWeight: FontWeight.w600,
                            ),
                          ),
                        ),
                        Icon(
                          search.isNotEmpty ||
                                  expandedGroups.contains(group.key)
                              ? Icons.keyboard_arrow_up
                              : Icons.keyboard_arrow_right,
                          size: 19,
                          color: ink,
                        ),
                      ],
                    ),
                  ),
                ),
                if (search.isNotEmpty || expandedGroups.contains(group.key))
                  for (final item in group.value)
                    InkWell(
                      onTap: () => toggle(follows, item),
                      child: Container(
                        height: 40,
                        padding: const EdgeInsets.symmetric(horizontal: 12),
                        decoration: const BoxDecoration(
                          border: Border(
                            top: BorderSide(color: Color(0xFFF1ECE7)),
                          ),
                        ),
                        child: Row(
                          children: [
                            SizedBox(
                              width: 27,
                              height: 27,
                              child: Center(child: techMark(item, size: 25)),
                            ),
                            const SizedBox(width: 10),
                            Expanded(
                              child: Text(
                                item,
                                style: const TextStyle(
                                  fontSize: 13,
                                  color: ink,
                                ),
                              ),
                            ),
                            Container(
                              width: 20,
                              height: 20,
                              alignment: Alignment.center,
                              decoration: BoxDecoration(
                                color: follows.contains(item)
                                    ? clay
                                    : Colors.white,
                                border: Border.all(
                                  color: follows.contains(item)
                                      ? clay
                                      : const Color(0xFFBFB6AF),
                                ),
                                borderRadius: BorderRadius.circular(4),
                              ),
                              child: follows.contains(item)
                                  ? const Icon(
                                      Icons.check,
                                      color: Colors.white,
                                      size: 15,
                                    )
                                  : null,
                            ),
                          ],
                        ),
                      ),
                    ),
              ],
            ),
          ),
        ],
        if (sections.isEmpty)
          const Padding(
            padding: EdgeInsets.all(12),
            child: Text(
              'No technologies match your search.',
              style: TextStyle(color: muted),
            ),
          ),
        Row(
          children: [
            Expanded(
              child: Text(
                '${follows.length} technologies selected',
                style: const TextStyle(color: muted, fontSize: 12),
              ),
            ),
            TextButton(
              onPressed: () => setState(follows.clear),
              child: const Text(
                'Clear all',
                style: TextStyle(color: clay, fontSize: 12),
              ),
            ),
          ],
        ),
      ],
    );
  }

  Widget alerts() => ListView(
    key: const ValueKey('onboarding-alerts'),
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
      ListTile(
        onTap: () => setState(() => delivery = 'in_app'),
        leading: Icon(
          delivery == 'in_app'
              ? Icons.radio_button_checked
              : Icons.radio_button_unchecked,
          color: clay,
        ),
        title: const Text('In-app only'),
        subtitle: const Text('See updates in your TechWatch feed.'),
      ),
      ListTile(
        onTap: () => setState(() => delivery = 'push'),
        leading: Icon(
          delivery == 'push'
              ? Icons.radio_button_checked
              : Icons.radio_button_unchecked,
          color: clay,
        ),
        title: const Text('Morning notification'),
        subtitle: const Text(
          'Your ranked brief, once a day at 7:00. Change it in Settings.',
        ),
      ),
      const Padding(
        padding: EdgeInsets.all(10),
        child: Text(
          'Your phone will ask for permission. You can turn this off at any time.',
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

class _HomeState extends State<Home> with WidgetsBindingObserver {
  late final brief = BriefState(widget.api.storage);
  bool briefOpen = false, briefReading = false, briefLoading = false;
  int destination = 0, section = 0, focus = 0;
  int feedRequest = 0;
  final sectionPositions = List<int>.filled(3, 0);
  final sectionStoryIds = List<String?>.filled(3, null);
  double sectionDrag = 0;
  bool sectionDragAllowed = false;
  bool listMode = false, loading = true;
  String query = '';
  bool searchLoading = false, searchFailed = false, searchByTechnology = false;
  bool trendingLoading = false, trendingFailed = false;
  int searchSequence = 0;
  Timer? searchTimer;
  List<Map<String, dynamic>> trendingTechnologies = [];
  final topicFilters = List<String>.filled(3, '');
  final technologyFilters = List<String>.filled(3, '');
  final stackView = <String>{};
  String? error;
  List<Map<String, dynamic>> items = [], saved = [], searchResults = [];
  Map<String, dynamic>? health;
  String? healthError;
  final pagerKey = GlobalKey<EditorialPagerState>();
  final searchController = TextEditingController();
  static const sections = ['Trending', 'Feed', 'AI'];
  static const sectionIds = ['trending', 'stack', 'ai'];
  String trendingPeriod = 'latest';
  String aiPeriod = 'latest';
  @override
  void initState() {
    super.initState();
    WidgetsBinding.instance.addObserver(this);
    BriefReminder.opened.addListener(openBrief);
    refresh();
    loadSaved();
    loadHealth();
    loadBrief();
    BriefReminder.restore(widget.api.storage);
  }

  Future<void> loadBrief() async {
    if (briefLoading) return;
    briefLoading = true;
    await brief.load(widget.api);
    briefLoading = false;
    if (mounted) setState(() {});
  }

  @override
  void didChangeAppLifecycleState(AppLifecycleState state) {
    // An app left open overnight shows the new edition in the morning.
    if (state == AppLifecycleState.resumed && !briefReading && brief.expired) {
      loadBrief();
    }
  }

  void openBrief() {
    if (!mounted) return;
    Navigator.of(context).popUntil((route) => route.isFirst);
    setState(() {
      destination = 0;
      briefOpen = true;
      briefReading = false;
    });
    if (brief.data == null || brief.expired) loadBrief();
  }

  void openBriefStory(Map<String, dynamic> story) {
    openStories(brief.items, story, label: 'Morning Brief', reading: true);
    brief.markRead(story);
  }

  /// Back returns from a story to the brief, then from the brief to Briefs.
  void leaveBrief() {
    if (briefReading) {
      openBrief();
    } else {
      setState(() => briefOpen = false);
      refresh();
    }
  }

  @override
  void dispose() {
    WidgetsBinding.instance.removeObserver(this);
    BriefReminder.opened.removeListener(openBrief);
    searchTimer?.cancel();
    searchController.dispose();
    super.dispose();
  }

  Future<void> refresh({bool reset = true}) async {
    final requestedSection = section;
    final request = ++feedRequest;
    if (reset) {
      sectionPositions[requestedSection] = 0;
      sectionStoryIds[requestedSection] = null;
    }
    setState(() {
      loading = true;
      error = null;
      briefReading = false;
    });
    try {
      final parameters = <String, List<String>>{
        'section': [sectionIds[section]],
        'include_related': ['true'],
      };
      if (sectionIds[section] == 'trending' || sectionIds[section] == 'ai') {
        parameters['period'] = [
          sectionIds[section] == 'ai' ? aiPeriod : trendingPeriod,
        ];
      }
      if (sectionIds[section] == 'stack') {
        parameters['personalized_feed'] = ['true'];
      }
      if (sectionIds[section] == 'stack' && stackView.isNotEmpty) {
        parameters['technology'] = stackView.toList();
      } else if (sectionIds[section] != 'stack' &&
          sectionIds[section] != 'trending' &&
          topicFilters[section].isNotEmpty) {
        parameters['topic'] = [topicFilters[section]];
      } else if (sectionIds[section] != 'stack' &&
          sectionIds[section] != 'trending' &&
          technologyFilters[section].isNotEmpty) {
        parameters['technology'] = [technologyFilters[section]];
      }
      final query = parameters.entries
          .expand(
            (entry) => entry.value.map(
              (value) =>
                  '${Uri.encodeQueryComponent(entry.key)}=${Uri.encodeQueryComponent(value)}',
            ),
          )
          .join('&');
      final path = '/v1/feed?$query';
      final data = await widget.api.cachedMap(
        path,
        'feed_${sectionIds[section]}_${parameters.toString()}',
      );
      if (mounted && request == feedRequest && section == requestedSection) {
        setState(() {
          items = records(data['items']);
          final savedId = sectionStoryIds[requestedSection];
          final savedIndex = savedId == null
              ? -1
              : items.indexWhere((item) => item['id']?.toString() == savedId);
          focus = items.isEmpty
              ? 0
              : savedIndex >= 0
              ? savedIndex
              : sectionPositions[requestedSection].clamp(0, items.length - 1);
          sectionPositions[requestedSection] = focus;
          loading = false;
        });
        WidgetsBinding.instance.addPostFrameCallback((_) {
          if (mounted &&
              request == feedRequest &&
              section == requestedSection) {
            pagerKey.currentState?.jumpToPage(focus);
          }
        });
      }
    } catch (_) {
      if (mounted && request == feedRequest && section == requestedSection) {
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
      if (mounted) {
        setState(() {
          health = result;
          healthError = null;
        });
      }
    } catch (_) {
      if (mounted) {
        setState(
          () => healthError = 'Service health is unavailable. Retry shortly.',
        );
      }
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

  void search(String value, {bool technology = false}) {
    searchTimer?.cancel();
    final request = ++searchSequence;
    setState(() {
      query = value;
      searchByTechnology = technology;
      searchResults = [];
      searchFailed = false;
      searchLoading = value.trim().isNotEmpty;
    });
    if (value.trim().isEmpty) return;
    searchTimer = Timer(const Duration(milliseconds: 220), () async {
      try {
        final data = await widget.api.getMap(
          '/v1/search?${technology ? 'technology' : 'q'}=${Uri.encodeQueryComponent(value.trim())}',
        );
        if (mounted && request == searchSequence) {
          setState(() {
            searchResults = records(data['stories']);
            searchLoading = false;
          });
        }
      } catch (_) {
        if (mounted && request == searchSequence) {
          setState(() {
            searchLoading = false;
            searchFailed = true;
          });
        }
      }
    });
  }

  Future<void> loadTrendingTechnologies() async {
    setState(() {
      trendingLoading = true;
      trendingFailed = false;
    });
    try {
      final result = await widget.api.getMap('/v1/explore');
      if (mounted) {
        setState(() {
          trendingTechnologies = records(result['technologies']);
          trendingLoading = false;
        });
      }
    } catch (_) {
      if (mounted) {
        setState(() {
          trendingLoading = false;
          trendingFailed = true;
        });
      }
    }
  }

  void openSearchStory(Map<String, dynamic> story) =>
      openStories(searchResults, story);

  void openStories(
    List<Map<String, dynamic>> stories,
    Map<String, dynamic> story, {
    String label = 'Search result',
    bool reading = false,
  }) {
    final index = stories.indexWhere((item) => item['id'] == story['id']);
    ++feedRequest;
    setState(() {
      destination = 0;
      briefOpen = false;
      briefReading = reading;
      section = 1;
      stackView.clear();
      listMode = false;
      loading = false;
      error = null;
      items = stories
          .map(
            (item) => {...item, 'search_result': true, 'result_label': label},
          )
          .toList();
      focus = index < 0 ? 0 : index;
      sectionPositions[section] = focus;
    });
    WidgetsBinding.instance.addPostFrameCallback((_) {
      if (mounted) pagerKey.currentState?.jumpToPage(focus);
    });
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
    final link = item['fictional'] == true
        ? null
        : '$shareBase/story/${Uri.encodeComponent(item['id'].toString())}';
    final label = item['fictional'] == true ? 'FICTIONAL SAMPLE: ' : '';
    final text = '$label$title\n$summary${link == null ? '' : '\n$link'}';
    await SharePlus.instance.share(ShareParams(text: text, subject: title));
  }

  void goSection(int value) {
    if (value < 0 || value >= sections.length || value == section) return;
    sectionPositions[section] = focus;
    if (focus >= 0 && focus < items.length) {
      sectionStoryIds[section] = items[focus]['id']?.toString();
    }
    setState(() {
      section = value;
      focus = sectionPositions[value];
      items = [];
      loading = true;
      briefReading = false;
    });
    refresh(reset: false);
  }

  void goDestination(int value) {
    final fromBrief = briefOpen || briefReading;
    setState(() {
      destination = value;
      briefOpen = false;
    });
    if (value == 0 && fromBrief) refresh();
    if (value == 1) loadTrendingTechnologies();
    if (value == 2) loadHealth();
    if (value == 3) loadSaved();
  }

  @override
  Widget build(BuildContext context) => PopScope(
    canPop: destination != 0 || !(briefOpen || briefReading),
    onPopInvokedWithResult: (popped, _) {
      if (!popped) leaveBrief();
    },
    child: screen(),
  );

  Widget screen() => Scaffold(
    body: SafeArea(
      child: Column(
        children: [
          if (destination == 0 && briefOpen) ...[
            header(),
            Expanded(
              child: BriefPage(
                brief: brief,
                loading: briefLoading,
                onOpen: openBriefStory,
                onRetry: loadBrief,
              ),
            ),
          ] else if (destination == 0) ...[
            header(),
            BriefStrip(brief: brief, reading: briefReading, onTap: openBrief),
            tabs(),
            controls(),
            Expanded(
              child: GestureDetector(
                behavior: HitTestBehavior.translucent,
                onHorizontalDragDown: (details) {
                  final x = details.globalPosition.dx;
                  final width = MediaQuery.sizeOf(context).width;
                  sectionDragAllowed = x >= 24 && x <= width - 24;
                  sectionDrag = 0;
                },
                onHorizontalDragUpdate: (details) {
                  if (sectionDragAllowed) {
                    sectionDrag += details.primaryDelta ?? 0;
                  }
                },
                onHorizontalDragEnd: (details) {
                  if (!sectionDragAllowed) return;
                  final velocity = details.primaryVelocity ?? 0;
                  if (sectionDrag.abs() >= 55 ||
                      (sectionDrag.abs() >= 30 &&
                          velocity.abs() >= 500 &&
                          velocity.sign == sectionDrag.sign)) {
                    goSection(section + (sectionDrag < 0 ? 1 : -1));
                  }
                  sectionDrag = 0;
                },
                child: feedBody(),
              ),
            ),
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
    const icons = ['briefs', 'explore', 'health', 'saved'];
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
                          WebIcon(icons[i], size: 22, color: color),
                          if (i == 2 && issueCount > 0)
                            Positioned(
                              top: -7,
                              right: -9,
                              child: Container(
                                constraints: const BoxConstraints(minWidth: 16),
                                height: 16,
                                padding: const EdgeInsets.symmetric(
                                  horizontal: 3,
                                ),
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
                      Flexible(
                        child: FittedBox(
                          fit: BoxFit.scaleDown,
                          child: Text(
                            labels[i],
                            maxLines: 1,
                            style: TextStyle(
                              color: color,
                              fontSize: 11,
                              fontWeight: selected
                                  ? FontWeight.w700
                                  : FontWeight.w400,
                            ),
                          ),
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
    height: MediaQuery.sizeOf(context).height <= 650 ? 60 : 74,
    padding: const EdgeInsets.symmetric(horizontal: 17),
    child: Row(
      children: [
        const Brand(width: 145),
        const Spacer(),
        IconButton(
          tooltip: 'Search',
          onPressed: () => goDestination(1),
          icon: const WebIcon('search', size: 24, color: ink),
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
          icon: const WebIcon('profile', size: 24, color: ink),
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
        sections.length,
        (i) => Expanded(
          child: InkWell(
            onTap: () => goSection(i),
            child: Column(
              mainAxisAlignment: MainAxisAlignment.end,
              children: [
                Padding(
                  padding: const EdgeInsets.symmetric(horizontal: 4),
                  child: FittedBox(
                    fit: BoxFit.scaleDown,
                    child: Text(
                      sections[i],
                      maxLines: 1,
                      style: TextStyle(
                        color: section == i ? clay : muted,
                        fontWeight: section == i
                            ? FontWeight.w700
                            : FontWeight.w400,
                        fontSize: 14,
                      ),
                    ),
                  ),
                ),
                const SizedBox(height: 10),
                Container(
                  height: 3,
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
    final active =
        sectionIds[section] == 'trending' || sectionIds[section] == 'ai'
        ? false
        : sectionIds[section] == 'stack'
        ? stackView.isNotEmpty
        : topicFilters[section].isNotEmpty ||
              technologyFilters[section].isNotEmpty;
    final fullLabel =
        sectionIds[section] == 'trending' || sectionIds[section] == 'ai'
        ? const {
            'latest': 'Latest',
            'week': 'This week',
            'month': 'This month',
          }[sectionIds[section] == 'ai' ? aiPeriod : trendingPeriod]!
        : sectionIds[section] == 'stack'
        ? stackView.isEmpty
              ? 'For you'
              : stackView.join(', ')
        : topicFilters[section].isNotEmpty
        ? topicFilters[section]
        : technologyFilters[section].isNotEmpty
        ? technologyFilters[section]
        : 'AI updates';
    final label = sectionIds[section] == 'stack' && stackView.length > 2
        ? '${stackView.length} technologies'
        : fullLabel;
    final width = MediaQuery.sizeOf(context).width - 24;
    final sideWidth = (width - (width < 340 ? 78.0 : 90.0)) / 2;
    final filterWidth = sideWidth;
    final modeWidth = sideWidth;
    Widget modeButton(bool value, String icon, String text) {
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
              border: selected
                  ? Border.all(color: const Color(0xFFECD7C8))
                  : null,
              boxShadow: selected
                  ? const [BoxShadow(color: Color(0x15573723), blurRadius: 5)]
                  : null,
            ),
            child: FittedBox(
              fit: BoxFit.scaleDown,
              child: Row(
                mainAxisSize: MainAxisSize.min,
                children: [
                  WebIcon(icon, size: 16, color: selected ? clay : muted),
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
                      child:
                          sectionIds[section] == 'trending' ||
                              sectionIds[section] == 'ai'
                          ? Padding(
                              padding: const EdgeInsets.symmetric(
                                horizontal: 7,
                              ),
                              child: DropdownButtonHideUnderline(
                                child: DropdownButton<String>(
                                  value: sectionIds[section] == 'ai'
                                      ? aiPeriod
                                      : trendingPeriod,
                                  isExpanded: true,
                                  icon: const Icon(
                                    Icons.keyboard_arrow_down,
                                    size: 15,
                                    color: clay,
                                  ),
                                  style: const TextStyle(
                                    color: ink,
                                    fontSize: 12,
                                    fontWeight: FontWeight.w700,
                                  ),
                                  items: const [
                                    DropdownMenuItem(
                                      value: 'latest',
                                      child: Center(child: Text('Latest')),
                                    ),
                                    DropdownMenuItem(
                                      value: 'week',
                                      child: Center(child: Text('This week')),
                                    ),
                                    DropdownMenuItem(
                                      value: 'month',
                                      child: Center(child: Text('This month')),
                                    ),
                                  ],
                                  onChanged: (value) {
                                    if (value == null ||
                                        value ==
                                            (sectionIds[section] == 'ai'
                                                ? aiPeriod
                                                : trendingPeriod)) {
                                      return;
                                    }
                                    setState(() {
                                      if (sectionIds[section] == 'ai') {
                                        aiPeriod = value;
                                      } else {
                                        trendingPeriod = value;
                                      }
                                    });
                                    refresh();
                                  },
                                ),
                              ),
                            )
                          : InkWell(
                              onTap: filterView,
                              borderRadius: BorderRadius.circular(10),
                              child: Padding(
                                padding: const EdgeInsets.symmetric(
                                  horizontal: 7,
                                ),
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
                                    const Icon(
                                      Icons.keyboard_arrow_down,
                                      size: 15,
                                      color: clay,
                                    ),
                                  ],
                                ),
                              ),
                            ),
                    ),
                    if (active)
                      IconButton(
                        tooltip: 'Clear temporary filter',
                        icon: const Icon(Icons.close, size: 15, color: clay),
                        constraints: const BoxConstraints(
                          minWidth: 25,
                          minHeight: 25,
                        ),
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
          const SizedBox(width: 4),
          Expanded(
            child: !listMode && items.isNotEmpty
                ? Row(
                    mainAxisAlignment: MainAxisAlignment.center,
                    children: [
                      SizedBox(
                        width: 14,
                        child: Semantics(
                          button: true,
                          label: 'Previous briefing',
                          child: GestureDetector(
                            onTap: focus > 0
                                ? () => pagerKey.currentState?.step(-1)
                                : null,
                            behavior: HitTestBehavior.opaque,
                            child: Icon(
                              Icons.arrow_upward,
                              size: 15,
                              color: focus > 0
                                  ? clay
                                  : clay.withValues(alpha: .3),
                            ),
                          ),
                        ),
                      ),
                      Expanded(
                        child: FittedBox(
                          fit: BoxFit.scaleDown,
                          child: Column(
                            mainAxisSize: MainAxisSize.min,
                            children: [
                              Text(
                                '${focus + 1} of ${items.length}',
                                maxLines: 1,
                                style: const TextStyle(
                                  fontSize: 11,
                                  color: ink,
                                  fontWeight: FontWeight.w700,
                                ),
                              ),
                              Text(
                                focus == items.length - 1
                                    ? 'Caught up'
                                    : 'Swipe up',
                                maxLines: 1,
                                style: const TextStyle(
                                  fontSize: 9,
                                  color: muted,
                                ),
                              ),
                            ],
                          ),
                        ),
                      ),
                      SizedBox(
                        width: 14,
                        child: Semantics(
                          button: true,
                          label: 'Next briefing',
                          child: GestureDetector(
                            onTap: focus < items.length - 1
                                ? () => pagerKey.currentState?.step(1)
                                : null,
                            behavior: HitTestBehavior.opaque,
                            child: Icon(
                              Icons.arrow_downward,
                              size: 15,
                              color: focus < items.length - 1
                                  ? clay
                                  : clay.withValues(alpha: .3),
                            ),
                          ),
                        ),
                      ),
                    ],
                  )
                : const SizedBox.shrink(),
          ),
          const SizedBox(width: 4),
          Container(
            width: modeWidth,
            height: 39,
            padding: const EdgeInsets.all(2),
            decoration: BoxDecoration(
              color: const Color(0xFFF6F2ED),
              border: Border.all(color: const Color(0xFFEEE5DE)),
              borderRadius: BorderRadius.circular(9),
            ),
            child: Row(
              children: [
                modeButton(false, 'cards', 'Cards'),
                modeButton(true, 'list', 'List'),
              ],
            ),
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
        sectionIds[section] == 'stack'
            ? 'Follow technologies in Settings to personalize Feed.'
            : 'No briefings in this section yet.',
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
      onPageChanged: (i) => setState(() {
        focus = i;
        sectionPositions[section] = i;
        if (briefReading) brief.markRead(items[i]);
      }),
      itemBuilder: (i) => Padding(
        padding: const EdgeInsets.fromLTRB(12, 0, 12, 8),
        child: BriefCard(
          item: items[i],
          isStack: sectionIds[section] == 'stack',
          isFollowed: strings(widget.prefs['follows'])
              .contains(items[i]['technology']),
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
    if (sectionIds[section] == 'stack') {
      final followed = strings(widget.prefs['follows']);
      final selected = stackView.toSet();
      var search = '';
      final expanded = <String>{};
      final result = await showModalBottomSheet<Set<String>>(
        context: context,
        isScrollControlled: true,
        showDragHandle: true,
        backgroundColor: const Color(0xFFFFFDFB),
        shape: const RoundedRectangleBorder(
          borderRadius: BorderRadius.vertical(top: Radius.circular(21)),
        ),
        builder: (sheetContext) => StatefulBuilder(
          builder: (sheetContext, setSheet) {
            final available = strings(widget.catalog['technologies']).toSet();
            final groups = stackGroups.entries
                .map(
                  (entry) => MapEntry(
                    entry.key,
                    entry.value
                        .where(
                          (item) =>
                              followed.contains(item) &&
                              available.contains(item) &&
                              item.toLowerCase().contains(search),
                        )
                        .toList(),
                  ),
                )
                .where((entry) => entry.value.isNotEmpty)
                .toList();
            return SafeArea(
              child: SizedBox(
                height: (MediaQuery.sizeOf(sheetContext).height * .85).clamp(
                  0.0,
                  760.0,
                ),
                child: Padding(
                  padding: const EdgeInsets.fromLTRB(20, 0, 20, 18),
                  child: Column(
                    crossAxisAlignment: CrossAxisAlignment.start,
                    children: [
                      Row(
                        children: [
                          const Expanded(
                            child: Text(
                              'Filter Feed',
                              style: TextStyle(
                                fontFamily: 'serif',
                                fontSize: 28,
                              ),
                            ),
                          ),
                          IconButton(
                            tooltip: 'Close filter',
                            onPressed: () => Navigator.pop(sheetContext),
                            style: IconButton.styleFrom(
                              backgroundColor: const Color(0xFFF5F0EC),
                            ),
                            icon: const Icon(Icons.close, size: 20),
                          ),
                        ],
                      ),
                      const Text(
                        'Show selected technologies for now. Your followed stack stays the same.',
                        style: TextStyle(color: muted, fontSize: 14),
                      ),
                      const SizedBox(height: 18),
                      TextField(
                        decoration: InputDecoration(
                          hintText: 'Search your followed technologies...',
                          filled: true,
                          fillColor: Colors.white,
                          contentPadding: const EdgeInsets.symmetric(
                            horizontal: 13,
                            vertical: 12,
                          ),
                          border: OutlineInputBorder(
                            borderRadius: BorderRadius.circular(9),
                          ),
                          enabledBorder: OutlineInputBorder(
                            borderRadius: BorderRadius.circular(9),
                            borderSide: const BorderSide(color: line),
                          ),
                        ),
                        onChanged: (value) => setSheet(() {
                          search = value.trim().toLowerCase();
                        }),
                      ),
                      const SizedBox(height: 10),
                      Expanded(
                        child: ListView(
                          children: [
                            if (followed.isEmpty)
                              const Padding(
                                padding: EdgeInsets.all(12),
                                child: Text(
                                  'No technologies followed yet. Add them in Settings.',
                                  style: TextStyle(color: muted),
                                ),
                              )
                            else if (groups.isEmpty)
                              const Padding(
                                padding: EdgeInsets.all(12),
                                child: Text(
                                  'No technologies match your search.',
                                  style: TextStyle(color: muted),
                                ),
                              )
                            else
                              for (final group in groups)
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
                                        onTap: () => setSheet(() {
                                          if (!expanded.add(group.key)) {
                                            expanded.remove(group.key);
                                          }
                                        }),
                                        child: Container(
                                          height: 44,
                                          padding: const EdgeInsets.symmetric(
                                            horizontal: 12,
                                          ),
                                          decoration: const BoxDecoration(
                                            color: Color(0xFFFBF8F5),
                                            borderRadius: BorderRadius.vertical(
                                              top: Radius.circular(11),
                                            ),
                                          ),
                                          child: Row(
                                            children: [
                                              Expanded(
                                                child: Text(
                                                  group.key,
                                                  style: const TextStyle(
                                                    fontSize: 14,
                                                    fontWeight: FontWeight.w600,
                                                  ),
                                                ),
                                              ),
                                              Icon(
                                                search.isNotEmpty ||
                                                        expanded.contains(
                                                          group.key,
                                                        )
                                                    ? Icons.keyboard_arrow_down
                                                    : Icons
                                                          .keyboard_arrow_right,
                                                size: 19,
                                              ),
                                            ],
                                          ),
                                        ),
                                      ),
                                      if (search.isNotEmpty ||
                                          expanded.contains(group.key))
                                        for (final item in group.value)
                                          InkWell(
                                            onTap: () => setSheet(() {
                                              if (!selected.add(item)) {
                                                selected.remove(item);
                                              }
                                            }),
                                            child: Container(
                                              height: 40,
                                              padding:
                                                  const EdgeInsets.symmetric(
                                                    horizontal: 12,
                                                  ),
                                              decoration: const BoxDecoration(
                                                border: Border(
                                                  top: BorderSide(
                                                    color: Color(0xFFF1ECE7),
                                                  ),
                                                ),
                                              ),
                                              child: Row(
                                                children: [
                                                  SizedBox(
                                                    width: 27,
                                                    height: 27,
                                                    child: Center(
                                                      child: techMark(
                                                        item,
                                                        size: 23,
                                                      ),
                                                    ),
                                                  ),
                                                  const SizedBox(width: 10),
                                                  Expanded(
                                                    child: Text(
                                                      item,
                                                      style: const TextStyle(
                                                        fontSize: 13,
                                                      ),
                                                    ),
                                                  ),
                                                  Container(
                                                    width: 19,
                                                    height: 19,
                                                    alignment: Alignment.center,
                                                    decoration: BoxDecoration(
                                                      color:
                                                          selected.contains(
                                                            item,
                                                          )
                                                          ? clay
                                                          : Colors.white,
                                                      border: Border.all(
                                                        color:
                                                            selected.contains(
                                                              item,
                                                            )
                                                            ? clay
                                                            : const Color(
                                                                0xFFBFB6AF,
                                                              ),
                                                      ),
                                                      borderRadius:
                                                          BorderRadius.circular(
                                                            4,
                                                          ),
                                                    ),
                                                    child:
                                                        selected.contains(item)
                                                        ? const Icon(
                                                            Icons.check,
                                                            size: 15,
                                                            color: Colors.white,
                                                          )
                                                        : null,
                                                  ),
                                                ],
                                              ),
                                            ),
                                          ),
                                    ],
                                  ),
                                ),
                          ],
                        ),
                      ),
                      Row(
                        children: [
                          Expanded(
                            child: Text(
                              selected.isEmpty
                                  ? 'All followed technologies'
                                  : '${selected.length} ${selected.length == 1 ? 'technology' : 'technologies'} selected',
                              style: const TextStyle(
                                color: muted,
                                fontSize: 12,
                              ),
                            ),
                          ),
                          if (followed.isNotEmpty)
                            TextButton(
                              onPressed: () => setSheet(selected.clear),
                              child: const Text(
                                'Show all',
                                style: TextStyle(
                                  color: clay,
                                  decoration: TextDecoration.underline,
                                  fontSize: 12,
                                ),
                              ),
                            ),
                        ],
                      ),
                      SizedBox(
                        width: double.infinity,
                        height: 45,
                        child: FilledButton(
                          style: FilledButton.styleFrom(
                            backgroundColor: clay,
                            shape: RoundedRectangleBorder(
                              borderRadius: BorderRadius.circular(9),
                            ),
                          ),
                          onPressed: () => Navigator.pop(
                            sheetContext,
                            Set<String>.from(selected),
                          ),
                          child: const Text('Show updates'),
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
      if (result != null && mounted) {
        setState(() {
          stackView.clear();
          stackView.addAll(result);
        });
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
      backgroundColor: const Color(0xFFFFFDFB),
      shape: const RoundedRectangleBorder(
        borderRadius: BorderRadius.vertical(top: Radius.circular(21)),
      ),
      builder: (sheetContext) => StatefulBuilder(
        builder: (sheetContext, setSheet) {
          final options = strings(
            widget.catalog[mode == 'topic' ? 'topics' : 'technologies'],
          ).where((value) => value.toLowerCase().contains(search)).toList();
          return SafeArea(
            child: SizedBox(
              height: MediaQuery.sizeOf(sheetContext).height * .85,
              child: Padding(
                padding: const EdgeInsets.fromLTRB(20, 0, 20, 20),
                child: Column(
                  crossAxisAlignment: CrossAxisAlignment.start,
                  children: [
                    Row(
                      children: [
                        Expanded(
                          child: Text(
                            'Filter ${sections[section]}',
                            style: const TextStyle(
                              fontFamily: 'serif',
                              fontSize: 28,
                            ),
                          ),
                        ),
                        IconButton(
                          onPressed: () => Navigator.pop(sheetContext),
                          icon: const Icon(Icons.close),
                        ),
                      ],
                    ),
                    const Text(
                      'Explore one topic or technology for now. Your followed interests stay the same.',
                      style: TextStyle(color: muted, fontSize: 14),
                    ),
                    const SizedBox(height: 18),
                    Row(
                      children: [
                        for (final entry in [
                          ('topic', 'Topics'),
                          ('technology', 'Technologies'),
                        ]) ...[
                          if (entry.$1 == 'technology')
                            const SizedBox(width: 8),
                          Expanded(
                            child: OutlinedButton(
                              onPressed: () => setSheet(() {
                                mode = entry.$1;
                                search = '';
                              }),
                              style: OutlinedButton.styleFrom(
                                minimumSize: const Size.fromHeight(38),
                                backgroundColor: mode == entry.$1
                                    ? clay
                                    : Colors.white,
                                foregroundColor: mode == entry.$1
                                    ? Colors.white
                                    : ink,
                                side: BorderSide(
                                  color: mode == entry.$1 ? clay : line,
                                ),
                                shape: RoundedRectangleBorder(
                                  borderRadius: BorderRadius.circular(9),
                                ),
                              ),
                              child: Text(entry.$2),
                            ),
                          ),
                        ],
                      ],
                    ),
                    const SizedBox(height: 12),
                    TextField(
                      key: ValueKey(mode),
                      decoration: InputDecoration(
                        hintText: mode == 'topic'
                            ? 'Search topics...'
                            : 'Search technologies...',
                        border: OutlineInputBorder(
                          borderRadius: BorderRadius.circular(9),
                        ),
                        enabledBorder: OutlineInputBorder(
                          borderRadius: BorderRadius.circular(9),
                          borderSide: const BorderSide(color: line),
                        ),
                        contentPadding: const EdgeInsets.symmetric(
                          horizontal: 13,
                          vertical: 12,
                        ),
                        filled: true,
                        fillColor: Colors.white,
                      ),
                      onChanged: (value) => setSheet(() {
                        search = value.toLowerCase();
                      }),
                    ),
                    const SizedBox(height: 12),
                    Expanded(
                      child: GridView.count(
                        crossAxisCount: 2,
                        crossAxisSpacing: 8,
                        mainAxisSpacing: 8,
                        childAspectRatio: 2.55,
                        children: [
                          for (final value in ['', ...options])
                            Builder(
                              builder: (context) {
                                final isSelected = value.isEmpty
                                    ? topicFilters[section].isEmpty &&
                                          technologyFilters[section].isEmpty
                                    : (mode == 'topic'
                                              ? topicFilters[section]
                                              : technologyFilters[section]) ==
                                          value;
                                return OutlinedButton(
                                  onPressed: () => Navigator.pop(
                                    sheetContext,
                                    value.isEmpty ? ['', ''] : [mode, value],
                                  ),
                                  style: OutlinedButton.styleFrom(
                                    padding: const EdgeInsets.symmetric(
                                      horizontal: 9,
                                    ),
                                    alignment: Alignment.centerLeft,
                                    backgroundColor: isSelected
                                        ? clay
                                        : Colors.white,
                                    foregroundColor: isSelected
                                        ? Colors.white
                                        : ink,
                                    side: BorderSide(
                                      color: isSelected ? clay : line,
                                    ),
                                    shape: RoundedRectangleBorder(
                                      borderRadius: BorderRadius.circular(9),
                                    ),
                                  ),
                                  child: Row(
                                    children: [
                                      Icon(
                                        value.isEmpty
                                            ? Icons.grid_view_outlined
                                            : iconFor(value),
                                        size: 19,
                                        color: isSelected ? Colors.white : clay,
                                      ),
                                      const SizedBox(width: 7),
                                      Expanded(
                                        child: Text(
                                          value.isEmpty ? 'All updates' : value,
                                          style: const TextStyle(fontSize: 12),
                                          maxLines: 2,
                                          overflow: TextOverflow.ellipsis,
                                        ),
                                      ),
                                    ],
                                  ),
                                );
                              },
                            ),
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
        technologyFilters[section] = selected[0] == 'technology'
            ? selected[1]
            : '';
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
            child: SizedBox(width: 78, height: 86, child: briefingImage(item)),
          ),
          const SizedBox(width: 12),
          Expanded(
            child: Column(
              crossAxisAlignment: CrossAxisAlignment.start,
              children: [
                Text(
                  '${item['technology'] ?? ''}${item['related_fallback'] == true
                      ? ' · Related news'
                      : item['latest_fallback'] == true
                      ? ' · Earlier'
                      : ''}${storyDate(context, item).isEmpty ? '' : ' · ${storyDate(context, item)}'}',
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
    padding: const EdgeInsets.fromLTRB(18, 24, 18, 30),
    children: [
      const Text(
        'Explore',
        style: TextStyle(fontFamily: 'serif', fontSize: 32, height: 1.1),
      ),
      const SizedBox(height: 8),
      const Text(
        'Search stories or browse technologies.',
        style: TextStyle(color: muted, fontSize: 14, height: 1.4),
      ),
      const SizedBox(height: 18),
      BriefEntry(brief: brief, onTap: openBrief),
      TextField(
        controller: searchController,
        onChanged: (value) => search(value),
        maxLength: 100,
        decoration: InputDecoration(
          prefixIcon: const Icon(Icons.search),
          hintText: 'Search stories',
          counterText: '',
          filled: true,
          fillColor: Colors.white,
          border: OutlineInputBorder(
            borderRadius: BorderRadius.circular(11),
            borderSide: const BorderSide(color: line),
          ),
          enabledBorder: OutlineInputBorder(
            borderRadius: BorderRadius.circular(11),
            borderSide: const BorderSide(color: line),
          ),
        ),
      ),
      const SizedBox(height: 20),
      if (query.trim().isNotEmpty) ...[
        if (searchLoading)
          const Text('Searching stories…', style: TextStyle(color: muted))
        else if (searchFailed)
          Align(
            alignment: Alignment.centerLeft,
            child: TextButton(
              onPressed: () => search(query, technology: searchByTechnology),
              child: const Text('Search unavailable. Retry'),
            ),
          )
        else ...[
          Text(
            '${searchResults.length} ${searchResults.length == 1 ? 'story' : 'stories'}',
            style: const TextStyle(color: muted, fontSize: 12),
          ),
          const SizedBox(height: 8),
          if (searchResults.isEmpty)
            const Text(
              'No matching stories found.',
              style: TextStyle(color: muted),
            )
          else
            for (final item in searchResults)
              storyRow(item, () => openSearchStory(item)),
        ],
      ] else ...[
        const Text(
          'Most covered technologies',
          style: TextStyle(fontFamily: 'serif', fontSize: 24),
        ),
        const SizedBox(height: 5),
        const Text(
          'Based on all published matching stories.',
          style: TextStyle(color: muted, fontSize: 13),
        ),
        const SizedBox(height: 14),
        if (trendingLoading)
          const Text('Loading technologies…', style: TextStyle(color: muted))
        else if (trendingFailed)
          Align(
            alignment: Alignment.centerLeft,
            child: TextButton(
              onPressed: loadTrendingTechnologies,
              child: const Text('Could not load technologies. Retry'),
            ),
          )
        else if (trendingTechnologies.isEmpty)
          const Text(
            'No technologies with matching stories yet.',
            style: TextStyle(color: muted),
          )
        else
          LayoutBuilder(
            builder: (context, constraints) => Wrap(
              spacing: 8,
              runSpacing: 8,
              children: trendingTechnologies.map((entry) {
                final name = entry['technology']?.toString() ?? '';
                final count = entry['story_count'] as int? ?? 0;
                return SizedBox(
                  width: (constraints.maxWidth - 8) / 2,
                  child: Material(
                    color: const Color(0xFFFFFDFA),
                    shape: RoundedRectangleBorder(
                      side: const BorderSide(color: line),
                      borderRadius: BorderRadius.circular(10),
                    ),
                    child: InkWell(
                      borderRadius: BorderRadius.circular(10),
                      onTap: () {
                        searchController.text = name;
                        search(name);
                      },
                      child: Container(
                        constraints: const BoxConstraints(minHeight: 67),
                        padding: const EdgeInsets.symmetric(
                          horizontal: 12,
                          vertical: 10,
                        ),
                        child: Row(
                          children: [
                            Expanded(
                              child: Column(
                                crossAxisAlignment: CrossAxisAlignment.start,
                                mainAxisSize: MainAxisSize.min,
                                children: [
                                  Text(
                                    name,
                                    style: const TextStyle(
                                      fontSize: 14,
                                      fontWeight: FontWeight.w600,
                                    ),
                                  ),
                                  const SizedBox(height: 4),
                                  Text(
                                    '$count ${count == 1 ? 'story' : 'stories'}',
                                    style: const TextStyle(
                                      fontSize: 12,
                                      color: muted,
                                    ),
                                  ),
                                ],
                              ),
                            ),
                            const Icon(
                              Icons.chevron_right,
                              color: clay,
                              size: 22,
                            ),
                          ],
                        ),
                      ),
                    ),
                  ),
                );
              }).toList(),
            ),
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
          const Text(
            'OFFICIAL SERVICE STATUS',
            style: TextStyle(
              color: clay,
              fontSize: 10,
              fontWeight: FontWeight.bold,
              letterSpacing: 2,
            ),
          ),
          const SizedBox(height: 5),
          const Text(
            'Service health',
            style: TextStyle(
              fontFamily: 'serif',
              fontSize: 34,
              color: ink,
              height: 1.08,
            ),
          ),
          const SizedBox(height: 8),
          const Text(
            'Incidents reported by the providers we monitor. Check the official status page before acting.',
            style: TextStyle(color: muted, fontSize: 13, height: 1.4),
          ),
          const SizedBox(height: 18),
          if (healthError != null)
            Text(healthError!, style: const TextStyle(color: clay)),
          Container(
            padding: const EdgeInsets.all(16),
            decoration: BoxDecoration(
              color: incidents.isNotEmpty
                  ? const Color(0xFFFFF2EB)
                  : const Color(0xFFF2F8F2),
              border: Border.all(
                color: incidents.isNotEmpty
                    ? const Color(0xFFE9BBAA)
                    : const Color(0xFFD2E8D8),
              ),
              borderRadius: BorderRadius.circular(14),
            ),
            child: Row(
              children: [
                const Icon(Icons.monitor_heart_outlined, size: 29, color: clay),
                const SizedBox(width: 12),
                Expanded(
                  child: Column(
                    crossAxisAlignment: CrossAxisAlignment.start,
                    children: [
                      Text(
                        offline
                            ? 'Live status unavailable offline'
                            : incidents.isNotEmpty
                            ? '${incidents.length} active ${incidents.length == 1 ? 'issue' : 'issues'} reported'
                            : complete
                            ? 'No active issues reported'
                            : 'Status coverage incomplete',
                        style: const TextStyle(
                          fontSize: 14,
                          fontWeight: FontWeight.w700,
                        ),
                      ),
                      const SizedBox(height: 3),
                      const Text(
                        'From monitored official provider pages.',
                        style: TextStyle(color: muted, fontSize: 12),
                      ),
                    ],
                  ),
                ),
              ],
            ),
          ),
          if (health != null && !offline) ...[
            const SizedBox(height: 8),
            Text(
              'Checked ${healthTime(health?['checked_at'])} · refreshes about every 3 minutes',
              style: const TextStyle(fontSize: 11, color: muted),
            ),
            Align(
              alignment: Alignment.centerRight,
              child: OutlinedButton(
                onPressed: loadHealth,
                style: OutlinedButton.styleFrom(
                  foregroundColor: clay,
                  side: const BorderSide(color: line),
                ),
                child: const Text('Refresh', style: TextStyle(fontSize: 12)),
              ),
            ),
            if (incidents.isNotEmpty) ...[
              const SizedBox(height: 16),
              const Text(
                'Active issues',
                style: TextStyle(fontFamily: 'serif', fontSize: 22),
              ),
              const SizedBox(height: 10),
            ],
            ...incidents.map(
              (incident) => Container(
                margin: const EdgeInsets.only(bottom: 9),
                padding: const EdgeInsets.all(14),
                decoration: BoxDecoration(
                  color: Colors.white,
                  border: Border.all(color: line),
                  borderRadius: BorderRadius.circular(13),
                ),
                child: Column(
                  crossAxisAlignment: CrossAxisAlignment.start,
                  children: [
                    Row(
                      children: [
                        Expanded(
                          child: Text(
                            '${incident['provider']}',
                            style: const TextStyle(
                              color: clay,
                              fontSize: 11,
                              fontWeight: FontWeight.w700,
                            ),
                          ),
                        ),
                        Container(
                          padding: const EdgeInsets.symmetric(
                            horizontal: 8,
                            vertical: 4,
                          ),
                          decoration: BoxDecoration(
                            color: const Color(0xFFFAE6E1),
                            borderRadius: BorderRadius.circular(12),
                          ),
                          child: Text(
                            '${incident['status']}',
                            style: const TextStyle(
                              color: Color(0xFFA42E1B),
                              fontSize: 10,
                              fontWeight: FontWeight.w700,
                            ),
                          ),
                        ),
                      ],
                    ),
                    const SizedBox(height: 8),
                    Text(
                      '${incident['title']}',
                      style: const TextStyle(
                        fontFamily: 'serif',
                        fontSize: 19,
                        height: 1.12,
                      ),
                    ),
                    if ('${incident['summary'] ?? ''}'.isNotEmpty) ...[
                      const SizedBox(height: 7),
                      Text(
                        '${incident['summary']}',
                        style: const TextStyle(
                          fontSize: 12,
                          color: Color(0xFF534A45),
                          height: 1.4,
                        ),
                      ),
                    ],
                    const SizedBox(height: 9),
                    const Divider(height: 1, color: Color(0xFFF0E9E2)),
                    const SizedBox(height: 9),
                    Text(
                      'Updated ${healthTime(incident['updated_at'])} · ${incident['impact']} impact',
                      style: const TextStyle(fontSize: 11, color: muted),
                    ),
                    const SizedBox(height: 10),
                    InkWell(
                      onTap: () => openSource({'source_url': incident['url']}),
                      child: const Text(
                        'View official status ↗',
                        style: TextStyle(
                          color: clay,
                          fontSize: 12,
                          fontWeight: FontWeight.w700,
                        ),
                      ),
                    ),
                  ],
                ),
              ),
            ),
            const SizedBox(height: 13),
            Text(
              'Monitored providers (${providers.length})',
              style: const TextStyle(fontFamily: 'serif', fontSize: 22),
            ),
            const SizedBox(height: 10),
            ...providers.map(
              (provider) => Container(
                margin: const EdgeInsets.only(bottom: 9),
                decoration: BoxDecoration(
                  color: Colors.white,
                  border: Border.all(color: line),
                  borderRadius: BorderRadius.circular(13),
                ),
                child: ListTile(
                  title: Text(
                    '${provider['name']}',
                    style: const TextStyle(
                      fontSize: 14,
                      fontWeight: FontWeight.w700,
                    ),
                  ),
                  subtitle: Text(
                    '${provider['description']}',
                    style: const TextStyle(fontSize: 11, color: muted),
                  ),
                  trailing: Text(
                    provider['available'] != true
                        ? 'Unavailable'
                        : provider['indicator'] == 'none'
                        ? 'Operational'
                        : 'Affected',
                    style: TextStyle(
                      fontSize: 10,
                      fontWeight: FontWeight.w700,
                      color: provider['indicator'] == 'none'
                          ? const Color(0xFF276344)
                          : clay,
                    ),
                  ),
                  onTap: () => openSource({'source_url': provider['url']}),
                ),
              ),
            ),
            const SizedBox(height: 8),
            const Text(
              'Provider status is public and may not reflect your account, region, or individual request. This screen is separate from TechWatch source-fetch health.',
              style: TextStyle(fontSize: 11, color: muted, height: 1.4),
            ),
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
                        () => openStories(saved, item, label: 'Saved'),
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
                  const Text(
                    'Followed topics',
                    style: TextStyle(fontFamily: 'serif', fontSize: 25),
                  ),
                  const Text(
                    'These choices shape your default Feed.',
                    style: TextStyle(color: muted),
                  ),
                  Expanded(
                    child: ListView(
                      children: strings(widget.catalog['topics'])
                          .map(
                            (value) => CheckboxListTile(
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
                          )
                          .toList(),
                    ),
                  ),
                  SizedBox(
                    width: double.infinity,
                    child: FilledButton(
                      onPressed: () => Navigator.pop(
                        sheetContext,
                        Set<String>.from(selected),
                      ),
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
      final update = <String, dynamic>{
        ...widget.prefs,
        'topics': result.toList(),
      };
      final value = Map<String, dynamic>.from(
        await widget.api.request('/v1/preferences', method: 'PUT', body: update)
            as Map,
      );
      await widget.api.storage.setString('preferences', jsonEncode(value));
      widget.prefs.addAll(value);
      if (mounted) setState(() {});
    } catch (_) {
      if (mounted) {
        ScaffoldMessenger.of(context).showSnackBar(
          const SnackBar(
            content: Text('Could not save followed topics. Try again.'),
          ),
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
      await BriefReminder.disable(widget.api.storage);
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
          subtitle: Text(
            '${strings(widget.prefs['topics']).length} topics followed',
          ),
          trailing: const Icon(Icons.chevron_right),
          onTap: editTopics,
        ),
        ListTile(
          leading: const Icon(Icons.layers_outlined, color: clay),
          title: const Text('Followed technologies'),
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
        Padding(
          padding: const EdgeInsets.fromLTRB(16, 8, 16, 8),
          child: ReminderPanel(storage: widget.api.storage),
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
