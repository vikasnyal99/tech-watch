import 'package:flutter/material.dart';
import 'package:flutter_test/flutter_test.dart';
import 'package:techwatch/main.dart';
import 'package:techwatch/api.dart';
import 'package:techwatch/reminder.dart';
import 'package:timezone/data/latest_all.dart' as zones;
import 'package:timezone/timezone.dart' as zoned;
import 'package:shared_preferences/shared_preferences.dart';
import 'package:flutter/rendering.dart';

void main() {
  for (final size in [const Size(360, 740), const Size(390, 844)]) {
    testWidgets('onboarding roles fit without scrolling at $size', (
      tester,
    ) async {
      SharedPreferences.setMockInitialValues({});
      final storage = await SharedPreferences.getInstance();
      tester.view.physicalSize = size;
      tester.view.devicePixelRatio = 1;
      tester.view.padding = const FakeViewPadding(top: 24, bottom: 24);
      addTearDown(tester.view.resetPhysicalSize);
      addTearDown(tester.view.resetDevicePixelRatio);
      addTearDown(tester.view.resetPadding);
      const roles = [
        'Software engineer',
        'Platform engineer',
        'DevOps / cloud / SRE',
        'Product manager',
        'Engineering leader',
      ];
      await tester.pumpWidget(
        MaterialApp(
          home: Onboarding(
            api: FixtureApi(storage),
            catalog: const {'roles': roles},
            initial: const {},
            done: (_) {},
          ),
        ),
      );
      await tester.pumpAndSettle();
      expect(tester.takeException(), isNull);
      final grid = find.byType(GridView);
      final scrollable = tester.state<ScrollableState>(
        find.descendant(of: grid, matching: find.byType(Scrollable)),
      );
      expect(scrollable.position.maxScrollExtent, 0);
      final gridRect = tester.getRect(grid);
      for (final role in roles) {
        expect(find.text(role), findsOneWidget);
        expect(gridRect.contains(tester.getCenter(find.text(role))), isTrue);
      }
      expect(find.text('Continue'), findsOneWidget);
      expect(find.text('Skip setup'), findsOneWidget);
      await tester.tap(find.text('Engineering leader'));
      await tester.pump();
      expect(
        tester
            .widget<ChoiceTile>(
              find.ancestor(
                of: find.text('Engineering leader'),
                matching: find.byType(ChoiceTile),
              ),
            )
            .selected,
        isTrue,
      );
    });
  }
  for (final size in [
    const Size(320, 640),
    const Size(360, 740),
    const Size(390, 844),
  ]) {
    testWidgets('onboarding topics fit and are selectable at $size', (
      tester,
    ) async {
      SharedPreferences.setMockInitialValues({});
      final storage = await SharedPreferences.getInstance();
      tester.view.physicalSize = size;
      tester.view.devicePixelRatio = 1;
      tester.view.padding = const FakeViewPadding(top: 24, bottom: 24);
      addTearDown(tester.view.resetPhysicalSize);
      addTearDown(tester.view.resetDevicePixelRatio);
      addTearDown(tester.view.resetPadding);
      const topics = [
        'Backend & APIs',
        'Frontend & Web',
        'Cloud infrastructure',
        'Kubernetes & containers',
        'CI/CD & Developer tools',
        'Reliability & observability',
        'Security',
        'AI models & APIs',
        'Data & databases',
        'Architecture & strategy',
      ];
      await tester.pumpWidget(
        MaterialApp(
          home: Onboarding(
            api: FixtureApi(storage),
            catalog: const {
              'roles': <String>[],
              'topics': topics,
              'technologies': <String>[],
            },
            initial: const {},
            done: (_) {},
          ),
        ),
      );
      await tester.pumpAndSettle();
      await tester.tap(find.text('Continue'));
      await tester.pumpAndSettle();
      expect(tester.takeException(), isNull);
      expect(find.byType(TextField), findsNothing);
      final grid = find.byType(GridView);
      final scrollable = tester.state<ScrollableState>(
        find.descendant(of: grid, matching: find.byType(Scrollable)),
      );
      expect(scrollable.position.maxScrollExtent, 0);
      final rect = tester.getRect(grid);
      for (final topic in topics) {
        expect(find.text(topic), findsOneWidget);
        expect(rect.contains(tester.getCenter(find.text(topic))), isTrue);
      }
      await tester.tap(find.text('Architecture & strategy'));
      await tester.pump();
      expect(
        tester
            .widget<ChoiceTile>(
              find.ancestor(
                of: find.text('Architecture & strategy'),
                matching: find.byType(ChoiceTile),
              ),
            )
            .selected,
        isTrue,
      );
      await tester.tap(find.text('Continue'));
      await tester.pumpAndSettle();
      expect(find.byType(TextField), findsOneWidget);
    });
  }
  testWidgets('onboarding topics remain selectable with enlarged text', (
    tester,
  ) async {
    SharedPreferences.setMockInitialValues({});
    final storage = await SharedPreferences.getInstance();
    tester.view.physicalSize = const Size(390, 844);
    tester.view.devicePixelRatio = 1;
    addTearDown(tester.view.resetPhysicalSize);
    addTearDown(tester.view.resetDevicePixelRatio);
    await tester.pumpWidget(
      MaterialApp(
        home: MediaQuery(
          data: const MediaQueryData(
            size: Size(390, 844),
            textScaler: TextScaler.linear(1.3),
          ),
          child: Onboarding(
            api: FixtureApi(storage),
            catalog: const {
              'roles': <String>[],
              'topics': [
                'Backend & APIs',
                'Frontend & Web',
                'Cloud infrastructure',
                'Kubernetes & containers',
                'CI/CD & Developer tools',
                'Reliability & observability',
                'Security',
                'AI models & APIs',
                'Data & databases',
                'Architecture & strategy',
              ],
            },
            initial: const {},
            done: (_) {},
          ),
        ),
      ),
    );
    await tester.pumpAndSettle();
    await tester.tap(find.text('Continue'));
    await tester.pumpAndSettle();
    expect(tester.takeException(), isNull);
    await tester.drag(find.byType(GridView), const Offset(0, -350));
    await tester.pumpAndSettle();
    await tester.tap(find.text('Architecture & strategy'));
    await tester.pump();
    expect(
      tester
          .widget<ChoiceTile>(
            find.ancestor(
              of: find.text('Architecture & strategy'),
              matching: find.byType(ChoiceTile),
            ),
          )
          .selected,
      isTrue,
    );
    expect(tester.takeException(), isNull);
  });
  testWidgets('onboarding remains usable with enlarged text', (tester) async {
    SharedPreferences.setMockInitialValues({});
    final storage = await SharedPreferences.getInstance();
    tester.view.physicalSize = const Size(390, 844);
    tester.view.devicePixelRatio = 1;
    addTearDown(tester.view.resetPhysicalSize);
    addTearDown(tester.view.resetDevicePixelRatio);
    await tester.pumpWidget(
      MaterialApp(
        home: MediaQuery(
          data: const MediaQueryData(
            size: Size(390, 844),
            textScaler: TextScaler.linear(1.3),
          ),
          child: Onboarding(
            api: FixtureApi(storage),
            catalog: const {
              'roles': [
                'Software engineer',
                'Platform engineer',
                'DevOps / cloud / SRE',
                'Product manager',
                'Engineering leader',
              ],
            },
            initial: const {},
            done: (_) {},
          ),
        ),
      ),
    );
    await tester.pumpAndSettle();
    expect(tester.takeException(), isNull);
    await tester.scrollUntilVisible(
      find.text('Engineering leader'),
      100,
      scrollable: find.descendant(
        of: find.byType(GridView),
        matching: find.byType(Scrollable),
      ),
    );
    await tester.tap(find.text('Engineering leader'));
    await tester.pump();
    expect(tester.takeException(), isNull);
  });
  testWidgets(
    'onboarding displays editable defaults and saves delivery preference',
    (tester) async {
      SharedPreferences.setMockInitialValues({});
      final storage = await SharedPreferences.getInstance();
      tester.view.physicalSize = const Size(390, 844);
      tester.view.devicePixelRatio = 1;
      addTearDown(tester.view.resetPhysicalSize);
      addTearDown(tester.view.resetDevicePixelRatio);
      final api = SavingFixtureApi(storage);
      const initial = <String, dynamic>{
        'roles': ['Software engineer'],
        'topics': [
          'Backend & APIs',
          'Frontend & Web',
          'Cloud infrastructure',
          'Security',
          'Data & databases',
        ],
        'follows': [
          'Python',
          'Node.js',
          'Java',
          'Go',
          'AWS',
          'Google Cloud',
          'Azure',
          'Cloudflare',
          'Akamai',
          'AI models',
          'React',
          'PostgreSQL',
          'Redis',
          'MySQL',
        ],
        'signals': ['Security', 'Breaking changes'],
        'alert_delivery': 'push',
      };
      await tester.pumpWidget(
        MaterialApp(
          home: Onboarding(
            api: api,
            catalog: const {
              'roles': ['Software engineer', 'Platform engineer'],
              'topics': [
                'Backend & APIs',
                'Frontend & Web',
                'Cloud infrastructure',
                'Security',
                'Data & databases',
              ],
              'technologies': [
                'Python',
                'Node.js',
                'Java',
                'Go',
                'AWS',
                'Google Cloud',
                'Azure',
                'Cloudflare',
                'Akamai',
                'AI models',
                'React',
                'PostgreSQL',
                'Redis',
                'MySQL',
                'Kubernetes',
              ],
            },
            initial: initial,
            done: (_) {},
          ),
        ),
      );
      await tester.pumpAndSettle();
      expect(
        tester
            .widget<ChoiceTile>(
              find.ancestor(
                of: find.text('Software engineer'),
                matching: find.byType(ChoiceTile),
              ),
            )
            .selected,
        isTrue,
      );
      await tester.tap(find.text('Software engineer'));
      await tester.tap(find.text('Platform engineer'));
      await tester.tap(find.text('Continue'));
      await tester.pumpAndSettle();
      expect(
        tester
            .widget<ChoiceTile>(
              find.ancestor(
                of: find.text('Security'),
                matching: find.byType(ChoiceTile),
              ),
            )
            .selected,
        isTrue,
      );
      await tester.tap(find.text('Security'));
      await tester.tap(find.text('Continue'));
      await tester.pumpAndSettle();
      await tester.drag(find.byType(ListView).last, const Offset(0, -2000));
      await tester.pumpAndSettle();
      expect(find.text('14 technologies selected'), findsOneWidget);
      await tester.tap(find.text('Continue'));
      await tester.pumpAndSettle();
      expect(find.text('Security advisories'), findsOneWidget);
      await tester.drag(find.byType(ListView).last, const Offset(0, -700));
      await tester.pumpAndSettle();
      expect(
        find.text(
          'Your ranked brief, once a day at 7:00. Change it in Settings.',
        ),
        findsOneWidget,
      );
      await tester.tap(find.text('Open Trending'));
      await tester.pumpAndSettle();
      expect(api.saved?['roles'], ['Platform engineer']);
      expect(api.saved?['topics'], isNot(contains('Security')));
      expect(api.saved?['follows'], hasLength(14));
      expect(api.saved?['signals'], ['Security', 'Breaking changes']);
      expect(api.saved?['alert_delivery'], 'push');
    },
  );
  testWidgets(
    'swipes follow Trending, Feed, AI and preserve reading position',
    (tester) async {
      SharedPreferences.setMockInitialValues({});
      final storage = await SharedPreferences.getInstance();
      tester.view.physicalSize = const Size(390, 844);
      tester.view.devicePixelRatio = 1;
      addTearDown(tester.view.resetPhysicalSize);
      addTearDown(tester.view.resetDevicePixelRatio);
      final api = FixtureApi(storage);
      await tester.pumpWidget(
        MaterialApp(
          home: Home(
            api: api,
            catalog: const {
              'technologies': ['Python'],
            },
            prefs: const {
              'follows': ['Python'],
            },
            onReset: () {},
          ),
        ),
      );
      await tester.pumpAndSettle();
      expect(api.lastFeedPath, contains('section=trending'));
      expect(find.text('Your Stack'), findsNothing);
      await tester.drag(find.byType(EditorialPager), const Offset(-180, 0));
      await tester.pumpAndSettle();
      expect(api.lastFeedPath, contains('section=stack'));
      expect(api.lastFeedPath, contains('personalized_feed=true'));
      await tester.drag(find.byType(EditorialPager), const Offset(0, -180));
      await tester.pumpAndSettle();
      expect(find.text('2 of 71'), findsOneWidget);
      await tester.drag(find.byType(EditorialPager), const Offset(-180, 0));
      await tester.pumpAndSettle();
      expect(api.lastFeedPath, contains('section=ai'));
      await tester.drag(find.byType(EditorialPager), const Offset(180, 0));
      await tester.pumpAndSettle();
      expect(api.lastFeedPath, contains('section=stack'));
      expect(find.text('2 of 71'), findsOneWidget);
      await tester.drag(find.byType(EditorialPager), const Offset(180, 0));
      await tester.pumpAndSettle();
      expect(api.lastFeedPath, contains('section=trending'));
      expect(tester.takeException(), isNull);
    },
  );
  testWidgets(
    'list swipes change sections while edge swipes leave navigation to the system',
    (tester) async {
      SharedPreferences.setMockInitialValues({});
      final storage = await SharedPreferences.getInstance();
      tester.view.physicalSize = const Size(390, 844);
      tester.view.devicePixelRatio = 1;
      addTearDown(tester.view.resetPhysicalSize);
      addTearDown(tester.view.resetDevicePixelRatio);
      final api = FixtureApi(storage);
      await tester.pumpWidget(
        MaterialApp(
          home: Home(
            api: api,
            catalog: const {},
            prefs: const {'follows': []},
            onReset: () {},
          ),
        ),
      );
      await tester.pumpAndSettle();
      await tester.tap(find.text('Feed'));
      await tester.pumpAndSettle();
      await tester.tap(find.text('List'));
      await tester.pumpAndSettle();
      await tester.dragFrom(const Offset(195, 450), const Offset(-120, 0));
      await tester.pumpAndSettle();
      expect(api.lastFeedPath, contains('section=ai'));
      await tester.dragFrom(const Offset(8, 450), const Offset(120, 0));
      await tester.pumpAndSettle();
      expect(api.lastFeedPath, contains('section=ai'));
      expect(tester.takeException(), isNull);
    },
  );
  for (final size in [const Size(320, 640), const Size(390, 844)]) {
    testWidgets('trending periods work at $size', (tester) async {
      SharedPreferences.setMockInitialValues({});
      final storage = await SharedPreferences.getInstance();
      tester.view.physicalSize = size;
      tester.view.devicePixelRatio = 1;
      addTearDown(tester.view.resetPhysicalSize);
      addTearDown(tester.view.resetDevicePixelRatio);
      final api = FixtureApi(storage);
      await tester.pumpWidget(
        MaterialApp(
          home: Home(
            api: api,
            catalog: const {},
            prefs: const {'follows': []},
            onReset: () {},
          ),
        ),
      );
      await tester.pumpAndSettle();
      await tester.tap(find.text('Trending'));
      await tester.pumpAndSettle();
      expect(api.lastFeedPath, contains('period=latest'));
      expect(find.text('Latest'), findsOneWidget);
      await tester.tap(find.byType(DropdownButton<String>));
      await tester.pumpAndSettle();
      expect(find.text('This week'), findsOneWidget);
      expect(find.text('This month'), findsOneWidget);
      await tester.tap(find.text('This week'));
      await tester.pumpAndSettle();
      expect(api.lastFeedPath, contains('period=week'));
      await tester.tap(find.byType(DropdownButton<String>));
      await tester.pumpAndSettle();
      await tester.tap(find.text('This month').last);
      await tester.pumpAndSettle();
      expect(api.lastFeedPath, contains('period=month'));
      expect(tester.takeException(), isNull);
    });
  }
  testWidgets(
    'stack filter groups followed technologies and applies a temporary selection',
    (tester) async {
      SharedPreferences.setMockInitialValues({});
      final storage = await SharedPreferences.getInstance();
      tester.view.physicalSize = const Size(390, 844);
      tester.view.devicePixelRatio = 1;
      addTearDown(tester.view.resetPhysicalSize);
      addTearDown(tester.view.resetDevicePixelRatio);
      final prefs = <String, dynamic>{
        'follows': ['Python', 'Kubernetes'],
      };
      await tester.pumpWidget(
        MaterialApp(
          home: Home(
            api: FixtureApi(storage),
            catalog: const {
              'technologies': ['Python', 'Kubernetes'],
            },
            prefs: prefs,
            onReset: () {},
          ),
        ),
      );
      await tester.pumpAndSettle();
      await tester.tap(find.text('Feed'));
      await tester.pumpAndSettle();
      await tester.tap(find.text('For you'));
      await tester.pumpAndSettle();
      expect(find.text('Languages & runtimes'), findsOneWidget);
      expect(find.text('Platforms & cloud'), findsOneWidget);
      await tester.tap(find.text('Languages & runtimes'));
      await tester.pumpAndSettle();
      await tester.tap(find.text('Python'));
      await tester.pumpAndSettle();
      expect(find.text('1 technology selected'), findsOneWidget);
      await tester.tap(find.text('Show updates'));
      await tester.pumpAndSettle();
      expect(find.text('Python'), findsOneWidget);
      expect(prefs['follows'], ['Python', 'Kubernetes']);
      expect(tester.takeException(), isNull);
    },
  );
  testWidgets('NGINX can be selected from the stack filter', (tester) async {
    SharedPreferences.setMockInitialValues({});
    final storage = await SharedPreferences.getInstance();
    tester.view.physicalSize = const Size(390, 844);
    tester.view.devicePixelRatio = 1;
    addTearDown(tester.view.resetPhysicalSize);
    addTearDown(tester.view.resetDevicePixelRatio);
    await tester.pumpWidget(
      MaterialApp(
        home: Home(
          api: FixtureApi(storage),
          catalog: const {
            'technologies': ['NGINX'],
          },
          prefs: const {
            'follows': ['NGINX'],
          },
          onReset: () {},
        ),
      ),
    );
    await tester.pumpAndSettle();
    await tester.tap(find.text('Feed'));
    await tester.pumpAndSettle();
    await tester.tap(find.text('For you'));
    await tester.pumpAndSettle();
    await tester.tap(find.text('Platforms & cloud'));
    await tester.pumpAndSettle();
    expect(find.text('NGINX'), findsOneWidget);
    await tester.tap(find.text('NGINX'));
    await tester.pumpAndSettle();
    expect(find.text('1 technology selected'), findsOneWidget);
    expect(tester.takeException(), isNull);
  });
  for (final size in [const Size(320, 640), const Size(390, 844)]) {
    for (final scale in [1.0, 1.3]) {
      testWidgets(
        'feed controls remain legible at $size and text scale $scale',
        (tester) async {
          SharedPreferences.setMockInitialValues({});
          final storage = await SharedPreferences.getInstance();
          tester.view.physicalSize = size;
          tester.view.devicePixelRatio = 1;
          addTearDown(tester.view.resetPhysicalSize);
          addTearDown(tester.view.resetDevicePixelRatio);
          await tester.pumpWidget(
            MaterialApp(
              builder: (context, child) => MediaQuery(
                data: MediaQuery.of(context)
                    .copyWith(textScaler: TextScaler.linear(scale)),
                child: child!,
              ),
              home: Home(
                api: FixtureApi(storage),
                catalog: const {},
                prefs: const {'follows': []},
                onReset: () {},
              ),
            ),
          );
          await tester.pumpAndSettle();
          for (final label in [
            '1 of 71',
            'Swipe up',
            'Feed',
            'Trending',
            'AI',
          ]) {
            final finder = find.text(label);
            expect(finder, findsOneWidget);
            final paragraph = tester.renderObject<RenderParagraph>(finder);
            expect(
              paragraph.didExceedMaxLines,
              isFalse,
              reason: '$label must not be clipped',
            );
            expect(tester.getRect(finder).width, greaterThan(0));
          }
          await tester.tap(find.bySemanticsLabel('Next briefing'));
          await tester.pumpAndSettle();
          expect(find.text('2 of 71'), findsOneWidget);
          expect(tester.takeException(), isNull);
        },
      );
    }
  }
  testWidgets('onboarding choice has a selected state', (tester) async {
    var selected = false;
    await tester.pumpWidget(
      MaterialApp(
        home: Scaffold(
          body: ChoiceTile(
            label: 'Cloud infrastructure',
            selected: selected,
            tap: () => selected = true,
          ),
        ),
      ),
    );
    await tester.tap(find.text('Cloud infrastructure'));
    expect(selected, isTrue);
  });

  testWidgets('related stack stories are labelled without claiming a follow', (
    tester,
  ) async {
    await tester.pumpWidget(
      MaterialApp(
        home: Scaffold(
          body: SizedBox(
            width: 320,
            height: 500,
            child: BriefCard(
              item: const {
                'id': 'related',
                'title': 'Developer release',
                'summary': 'A source backed developer update.',
                'technology': 'Other',
                'type': 'release',
                'published_at': '2026-11-25',
                'related_fallback': true,
              },
              isStack: true,
              saved: false,
              onSave: () {},
              onShare: () {},
              onSource: () {},
            ),
          ),
        ),
      ),
    );
    await tester.pumpAndSettle();
    expect(find.text('Related news'), findsOneWidget);
    expect(find.text('Nov 25, 2026'), findsOneWidget);
    expect(find.text('Matches AI models'), findsNothing);
    await tester.tap(find.text('Impact & actions'));
    await tester.pumpAndSettle();
    expect(
      find.text(
        'Related developer news; this technology may not be in your stack.',
      ),
      findsOneWidget,
    );
    expect(tester.takeException(), isNull);
  });
  for (final height in [380.0, 440.0, 600.0]) {
    testWidgets('artwork is the same size for every story at $height', (
      tester,
    ) async {
      final sizes = <Size>{};
      for (final (type, words) in [('release', 5), ('security', 90)]) {
        await tester.pumpWidget(
          MaterialApp(
            home: Scaffold(
              body: SizedBox(
                width: 360,
                height: height,
                child: BriefCard(
                  item: {
                    'id': '$type$words',
                    'title': 'Developer update',
                    'summary': 'word ' * words,
                    'technology': 'Other',
                    'type': type,
                  },
                  saved: false,
                  onSave: () {},
                  onShare: () {},
                  onSource: () {},
                ),
              ),
            ),
          ),
        );
        sizes.add(tester.getSize(find.byType(Image).first));
      }
      expect(sizes, hasLength(1));
      expect(tester.takeException(), isNull);
    });
  }
  testWidgets('older trending fallback displays its date', (tester) async {
    await tester.pumpWidget(
      MaterialApp(
        home: Scaffold(
          body: SizedBox(
            width: 320,
            height: 500,
            child: BriefCard(
              item: const {
                'id': 'older',
                'title': 'Official release',
                'summary': 'A source backed update for developers.',
                'technology': 'Python',
                'type': 'release',
                'published_at': '2026-11-25T12:00:00Z',
                'latest_fallback': true,
              },
              saved: false,
              onSave: () {},
              onShare: () {},
              onSource: () {},
            ),
          ),
        ),
      ),
    );
    await tester.pumpAndSettle();
    expect(find.text('Earlier'), findsOneWidget);
    expect(find.text('Nov 25, 2026'), findsOneWidget);
    expect(tester.takeException(), isNull);
  });
  for (final size in [const Size(320, 640), const Size(390, 844)]) {
    testWidgets(
      'Explore searches stories and browses trending technologies at $size',
      (tester) async {
        SharedPreferences.setMockInitialValues({});
        final storage = await SharedPreferences.getInstance();
        tester.view.physicalSize = size;
        tester.view.devicePixelRatio = 1;
        addTearDown(tester.view.resetPhysicalSize);
        addTearDown(tester.view.resetDevicePixelRatio);
        await tester.pumpWidget(
          MaterialApp(
            home: Home(
              api: ExploreFixtureApi(storage),
              catalog: const {},
              prefs: const {'follows': []},
              onReset: () {},
            ),
          ),
        );
        await tester.pumpAndSettle();
        await tester.tap(find.text('Explore'));
        await tester.pumpAndSettle();
        expect(find.text('Most covered technologies'), findsOneWidget);
        expect(find.text('3 stories'), findsOneWidget);
        await tester.tap(find.text('Python'));
        await tester.pump(const Duration(milliseconds: 300));
        await tester.pumpAndSettle();
        expect(find.text('Python security update'), findsOneWidget);
        expect(find.text('Most covered technologies'), findsNothing);
        await tester.tap(find.text('Python security update'));
        await tester.pumpAndSettle();
        expect(find.text('Search result'), findsOneWidget);
        expect(find.text('Matches AI models'), findsNothing);
        expect(tester.takeException(), isNull);
      },
    );
  }
  testWidgets('briefing card keeps its actions visible in a phone viewport', (
    tester,
  ) async {
    tester.view.physicalSize = const Size(390, 640);
    tester.view.devicePixelRatio = 1;
    addTearDown(tester.view.resetPhysicalSize);
    addTearDown(tester.view.resetDevicePixelRatio);
    final item = <String, dynamic>{
      'id': 'example',
      'type': 'release',
      'technology': 'Kubernetes',
      'title': 'Kubernetes release: what platform teams should review',
      'summary': 'This release changes supported versions and removes older APIs used by some workloads. Platform teams should review upgrade prerequisites, check add-on compatibility, and compare cluster behavior with the official release notes before rollout. The rollout plan should account for control plane, node, networking and storage components. The release notes should identify the exact affected APIs and the supported version path so the team can stage the upgrade and check workloads before production.',
      'why_it_matters': 'Clusters and add-ons using removed APIs may need changes before a safe upgrade.',
      'next_action': 'Inventory API usage and test the upgrade in a non-production cluster.',
      'source_label': 'Official Kubernetes release notes',
      'source_url': 'https://example.com',
      'fictional': false,
    };
    await tester.pumpWidget(
      MaterialApp(
        home: Scaffold(
          body: SafeArea(
            child: SizedBox(
              height: 400,
              child: BriefCard(
                item: item,
                saved: false,
                onSave: () {},
                onShare: () {},
                onSource: () {},
              ),
            ),
          ),
        ),
      ),
    );
    expect(find.text('Read source'), findsOneWidget);
    expect(find.bySemanticsLabel('Save briefing'), findsOneWidget);
    expect(find.bySemanticsLabel('Share briefing'), findsOneWidget);
    expect(find.text('Impact & actions'), findsOneWidget);
    expect(
      tester.getTopLeft(find.text('Read source')).dy,
      greaterThan(
        tester.getBottomLeft(find.text(item['summary'] as String)).dy,
      ),
    );
    await tester.tap(find.text('Impact & actions'));
    await tester.pumpAndSettle();
    expect(find.text('Impact & next steps'), findsOneWidget);
    expect(find.text('Why it matters'), findsOneWidget);
    expect(find.text('What to check'), findsOneWidget);
    expect(
      find.textContaining('This release changes supported versions'),
      findsOneWidget,
    );
    expect(tester.takeException(), isNull);
  });

  for (final viewport in [const Size(320, 640), const Size(390, 844)]) {
    testWidgets('source remains below the full summary at $viewport', (
      tester,
    ) async {
      tester.view.physicalSize = viewport;
      tester.view.devicePixelRatio = 1;
      addTearDown(tester.view.resetPhysicalSize);
      addTearDown(tester.view.resetDevicePixelRatio);
      const summary =
          'The update introduces a new feature for developers and explains who can use it. Teams can review their existing configuration and read the release notes before enabling the change. The announcement also describes availability and documents the steps needed to adopt the update in existing projects.';
      final item = <String, dynamic>{
        'title': 'A meaningful title about a software update',
        'summary': summary,
        'source_label': 'Official release notes',
        'source_url': 'https://example.com/release',
        'technology': 'Python',
        'type': 'release',
      };
      var opened = false;
      await tester.pumpWidget(
        MaterialApp(
          home: Scaffold(
            body: SizedBox(
              width: viewport.width,
              height: viewport.height - 240,
              child: BriefCard(
                item: item,
                saved: false,
                onSave: () {},
                onShare: () {},
                onSource: () {
                  opened = true;
                },
              ),
            ),
          ),
        ),
      );
      expect(
        tester.getTopLeft(find.text('Read source')).dy,
        greaterThan(tester.getBottomLeft(find.text(summary)).dy),
      );
      expect(
        tester.getBottomRight(find.text('Read source')).dy,
        lessThan(viewport.height - 240),
      );
      await tester.tap(find.text('Read source'));
      expect(opened, isTrue);
      expect(tester.takeException(), isNull);
    });
  }

  testWidgets(
    'editorial pager follows a swipe and snaps back from a short drag',
    (tester) async {
      final items = <Map<String, dynamic>>[
        {'id': 'first'},
        {'id': 'second'},
      ];
      var current = 0;
      await tester.pumpWidget(
        MaterialApp(
          home: Scaffold(
            body: SizedBox(
              height: 400,
              child: EditorialPager(
                items: items,
                initialIndex: 0,
                reducedMotion: false,
                onPageChanged: (value) => current = value,
                itemBuilder: (index) => Center(child: Text(items[index]['id'])),
              ),
            ),
          ),
        ),
      );
      await tester.drag(find.byType(EditorialPager), const Offset(0, -180));
      await tester.pumpAndSettle();
      expect(current, 1);
      expect(find.text('second'), findsOneWidget);
      await tester.timedDrag(
        find.byType(EditorialPager),
        const Offset(0, 50),
        const Duration(milliseconds: 400),
      );
      await tester.pumpAndSettle();
      expect(current, 1);
      expect(find.text('first'), findsNothing);
    },
  );

  testWidgets('reduced motion changes cards immediately', (tester) async {
    var current = 0;
    await tester.pumpWidget(
      MaterialApp(
        home: Scaffold(
          body: SizedBox(
            height: 400,
            child: EditorialPager(
              items: const [
                {'id': 'first'},
                {'id': 'second'},
              ],
              initialIndex: 0,
              reducedMotion: true,
              onPageChanged: (value) => current = value,
              itemBuilder: (index) => Center(child: Text('card $index')),
            ),
          ),
        ),
      ),
    );
    await tester.drag(find.byType(EditorialPager), const Offset(0, -180));
    await tester.pump();
    expect(current, 1);
    expect(find.text('card 1'), findsOneWidget);
  });

  for (final size in [const Size(320, 640), const Size(390, 844)]) {
    testWidgets('morning brief reads to the end and back at $size', (
      tester,
    ) async {
      SharedPreferences.setMockInitialValues({});
      final storage = await SharedPreferences.getInstance();
      tester.view.physicalSize = size;
      tester.view.devicePixelRatio = 1;
      addTearDown(tester.view.resetPhysicalSize);
      addTearDown(tester.view.resetDevicePixelRatio);
      await tester.pumpWidget(
        MaterialApp(
          home: Home(
            api: BriefFixtureApi(storage),
            catalog: const {},
            prefs: const {'reduced_motion': true},
            onReset: () {},
          ),
        ),
      );
      await tester.pumpAndSettle();
      expect(find.text('3 stories'), findsOneWidget);
      await tester.tap(find.byType(BriefStrip));
      await tester.pumpAndSettle();
      expect(find.byType(BriefPage), findsOneWidget);
      await tester.tap(find.text('Start reading'));
      await tester.pumpAndSettle();
      expect(find.text('1 of 3'), findsOneWidget);
      expect(find.text('All stories'), findsOneWidget);
      for (var i = 0; i < 2; i++) {
        await tester.tap(find.byIcon(Icons.arrow_downward));
        await tester.pumpAndSettle();
      }
      expect(find.text('You’re all caught up'), findsOneWidget);
      // The system back gesture returns to the brief, not out of the app.
      await tester.binding.handlePopRoute();
      await tester.pumpAndSettle();
      expect(find.byType(BriefPage), findsOneWidget);
      expect(find.text('Start reading'), findsNothing);
      await tester.scrollUntilVisible(find.text('You’re all caught up'), 200);
      await tester.binding.handlePopRoute();
      await tester.pumpAndSettle();
      expect(find.byType(EditorialPager), findsOneWidget);
      expect(find.text('Morning Brief'), findsNothing);
      expect(tester.takeException(), isNull);
    });
  }

  test('read stories belong to one edition only', () async {
    SharedPreferences.setMockInitialValues({});
    final storage = await SharedPreferences.getInstance();
    final brief = BriefState(storage);
    await brief.load(BriefFixtureApi(storage));
    brief.markRead(brief.items.first);
    expect(brief.left, 2);
    brief.data = {...brief.data!, 'date': '2026-12-29'};
    expect(brief.left, 3);
    expect(brief.expired, isFalse);
  });

  test('reminder uses the next chosen local hour, across clock changes', () {
    zones.initializeTimeZones();
    final york = zoned.getLocation('America/New_York');
    expect(
      BriefReminder.nextAt(7, zoned.TZDateTime(york, 2026, 12, 28, 6, 59)),
      zoned.TZDateTime(york, 2026, 12, 28, 7),
    );
    final change = BriefReminder.nextAt(
      7,
      zoned.TZDateTime(york, 2027, 3, 13, 7),
    );
    expect((change.day, change.hour), (14, 7));
  });
}

class BriefFixtureApi extends FixtureApi {
  BriefFixtureApi(super.storage);
  @override
  Future<Map<String, dynamic>> getMap(String path) async =>
      !path.startsWith('/v1/brief')
      ? {'items': []}
      : {
          'date': '2026-12-28',
          'next_at': '2099-12-29T06:00:00+05:30',
          'items': [
            for (var i = 0; i < 3; i++)
              {
                'id': 'b$i',
                'release_id': 'r$i',
                'part': i < 2 ? 'ai' : 'more',
                'earlier': i == 2,
                'type': 'update',
                'technology': 'Python',
                'title':
                    'A considerably long headline number $i for this brief',
                'summary': 'What changed and who is affected. ' * 8,
                'why_it_matters': 'It changes how a team ships its software.',
                'published_at': '2026-12-27',
                'source_label': 'Python official source',
              },
          ],
        };
}

class FixtureApi extends TechWatchApi {
  FixtureApi(SharedPreferences storage) : super(storage, 'fixture');
  bool reverseFeed = false;
  String? lastFeedPath;

  @override
  Future<Map<String, dynamic>> cachedMap(String path, String key) async {
    lastFeedPath = path;
    return {
      'items': List.generate(
        71,
        (i) => {
          'id': '${reverseFeed && path.contains('section=stack') ? 70 - i : i}',
          'type': 'security',
          'technology': 'Python',
          'title': 'Rucio SSH token authentication vulnerability',
          'summary': 'Rucio accepts SSH challenge tokens as authentication credentials.',
          'source_label': 'GitHub reviewed advisory',
          'fictional': false,
        },
      ),
    };
  }

  @override
  Future<Map<String, dynamic>> getMap(String path) async => {'items': []};
}

class SavingFixtureApi extends TechWatchApi {
  SavingFixtureApi(SharedPreferences storage) : super(storage, 'fixture');
  Map<String, dynamic>? saved;
  @override
  Future<dynamic> request(
    String path, {
    String method = 'GET',
    Object? body,
  }) async {
    saved = Map<String, dynamic>.from(body as Map);
    return saved;
  }
}

class ExploreFixtureApi extends FixtureApi {
  ExploreFixtureApi(super.storage);
  @override
  Future<Map<String, dynamic>> getMap(String path) async {
    if (path == '/v1/explore') {
      return {
        'technologies': [
          {'technology': 'Python', 'story_count': 3},
          {'technology': 'Go', 'story_count': 1},
        ],
      };
    }
    if (path.startsWith('/v1/search')) {
      return {
        'stories': [
          {
            'id': 'found',
            'title': 'Python security update',
            'summary': 'A Python update for developers.',
            'technology': 'Python',
            'type': 'security',
            'fictional': false,
            'source_label': 'Official source',
          },
        ],
      };
    }
    return {'items': []};
  }
}
