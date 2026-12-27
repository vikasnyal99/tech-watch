part of 'main.dart';

const briefTint = Color(0xFFFBEEE7), briefEdge = Color(0xFFEFD3C6);

/// Today's edition and which of its stories have been read on this device.
class BriefState {
  BriefState(this.storage);
  final SharedPreferences storage;
  Map<String, dynamic>? data;
  bool failed = false;

  List<Map<String, dynamic>> get items => records(data?['items']);
  int get count => items.length;

  Set<String> get read {
    try {
      final saved = jsonDecode(storage.getString('brief_read') ?? '{}') as Map;
      return saved['date'] == data?['date']
          ? strings(saved['read']).toSet()
          : {};
    } catch (_) {
      return {};
    }
  }

  int get left {
    final done = read;
    return items.where((item) => !done.contains(item['release_id'])).length;
  }

  bool get expired {
    final next = DateTime.tryParse(data?['next_at']?.toString() ?? '');
    return next != null && !DateTime.now().isBefore(next);
  }

  Future<void> load(TechWatchApi api) async {
    try {
      final offset = DateTime.now().timeZoneOffset.inMinutes;
      final result = await api.getMap('/v1/brief?offset=$offset');
      data = result['date'] == null ? null : result;
      failed = false;
      if (data != null) await storage.setString('brief', jsonEncode(data));
    } catch (_) {
      failed = true;
      final cached = storage.getString('brief');
      if (data == null && cached != null) {
        data = Map<String, dynamic>.from(jsonDecode(cached) as Map);
      }
    }
  }

  void markRead(Map<String, dynamic> item) {
    final id = item['release_id']?.toString();
    if (id == null || data == null) return;
    final done = read;
    if (done.add(id)) {
      storage.setString(
        'brief_read',
        jsonEncode({'date': data!['date'], 'read': done.toList()}),
      );
    }
  }
}

String storyCount(int count) => '$count ${count == 1 ? 'story' : 'stories'}';

/// The slim bar above the tabs: opens the brief, or returns to it.
class BriefStrip extends StatelessWidget {
  const BriefStrip({
    super.key,
    required this.brief,
    required this.reading,
    required this.onTap,
  });
  final BriefState brief;
  final bool reading;
  final VoidCallback onTap;

  @override
  Widget build(BuildContext context) {
    final left = brief.left, count = brief.count;
    if (!reading && left == 0) return const SizedBox.shrink();
    final title = reading && left == 0
        ? 'You’re all caught up'
        : 'Morning Brief';
    final note = reading
        ? (left == 0 ? 'Back to brief' : 'All stories')
        : left == count
        ? storyCount(count)
        : '$left left';
    return Padding(
      padding: const EdgeInsets.fromLTRB(12, 0, 12, 4),
      child: Material(
        color: briefTint,
        shape: RoundedRectangleBorder(
          side: const BorderSide(color: briefEdge),
          borderRadius: BorderRadius.circular(9),
        ),
        child: InkWell(
          onTap: onTap,
          borderRadius: BorderRadius.circular(9),
          child: Padding(
            padding: const EdgeInsets.symmetric(horizontal: 11, vertical: 8),
            child: Row(
              children: [
                Icon(
                  reading ? Icons.arrow_back : Icons.auto_awesome_outlined,
                  size: 17,
                  color: clay,
                ),
                const SizedBox(width: 8),
                Expanded(
                  child: Text(
                    title,
                    maxLines: 1,
                    overflow: TextOverflow.ellipsis,
                    style: const TextStyle(
                      color: clay,
                      fontSize: 13,
                      fontWeight: FontWeight.w700,
                    ),
                  ),
                ),
                Text(note, style: const TextStyle(fontSize: 12, color: muted)),
                if (!reading)
                  const Icon(Icons.chevron_right, size: 18, color: clay),
              ],
            ),
          ),
        ),
      ),
    );
  }
}

/// The permanent entry in Explore.
class BriefEntry extends StatelessWidget {
  const BriefEntry({super.key, required this.brief, required this.onTap});
  final BriefState brief;
  final VoidCallback onTap;

  @override
  Widget build(BuildContext context) => brief.count == 0
      ? const SizedBox.shrink()
      : Padding(
          padding: const EdgeInsets.only(bottom: 14),
          child: Material(
            color: briefTint,
            shape: RoundedRectangleBorder(
              side: const BorderSide(color: briefEdge),
              borderRadius: BorderRadius.circular(11),
            ),
            child: ListTile(
              onTap: onTap,
              leading: CircleAvatar(
                radius: 18,
                backgroundColor: Colors.white,
                child: Icon(
                  brief.left == 0 ? Icons.check : Icons.auto_awesome_outlined,
                  size: 19,
                  color: clay,
                ),
              ),
              title: const Text(
                'Morning Brief',
                style: TextStyle(fontWeight: FontWeight.w700),
              ),
              subtitle: Text(
                brief.left == 0
                    ? 'You’re all caught up'
                    : '${brief.left} of ${storyCount(brief.count)} to read',
              ),
              trailing: const Icon(Icons.chevron_right, color: clay),
            ),
          ),
        );
}

class BriefPage extends StatelessWidget {
  const BriefPage({
    super.key,
    required this.brief,
    required this.loading,
    required this.onOpen,
    required this.onRetry,
  });
  final BriefState brief;
  final bool loading;
  final ValueChanged<Map<String, dynamic>> onOpen;
  final Future<void> Function() onRetry;

  @override
  Widget build(BuildContext context) {
    final items = brief.items, read = brief.read, left = brief.left;
    final labels = MaterialLocalizations.of(context);
    final date = DateTime.tryParse(brief.data?['date']?.toString() ?? '');
    final words = items.fold<int>(
      0,
      (n, item) =>
          n +
          '${item['title']} ${item['summary']}'.split(RegExp(r'\s+')).length,
    );
    final next = DateTime.tryParse(brief.data?['next_at']?.toString() ?? '')
        ?.toLocal();
    final unread = items
        .where((item) => !read.contains(item['release_id']))
        .firstOrNull;
    return RefreshIndicator(
      onRefresh: onRetry,
      child: ListView(
        padding: const EdgeInsets.fromLTRB(18, 18, 18, 28),
        children: [
          Text(
            date == null ? 'TODAY' : labels.formatFullDate(date),
            style: const TextStyle(
              color: clay,
              fontSize: 11,
              fontWeight: FontWeight.w700,
              letterSpacing: 1,
            ),
          ),
          const SizedBox(height: 5),
          const Text(
            'Morning Brief',
            style: TextStyle(fontFamily: 'serif', fontSize: 32, height: 1.1),
          ),
          const SizedBox(height: 7),
          if (brief.data == null) ...[
            Text(
              loading ? 'Preparing your brief…' : 'Could not load your brief. Check your connection and try again.',
              style: const TextStyle(color: muted),
            ),
            if (!loading)
              Align(
                alignment: Alignment.centerLeft,
                child: TextButton(
                  onPressed: onRetry,
                  child: const Text('Retry'),
                ),
              ),
          ] else if (items.isEmpty)
            const Text(
              'A quiet morning. No major developer news since yesterday’s brief.',
              style: TextStyle(color: muted, height: 1.4),
            )
          else ...[
            Text(
              '${storyCount(items.length)} · about ${(words / 200).round().clamp(1, 60)} min',
              style: const TextStyle(color: muted, fontSize: 14),
            ),
            if (unread != null) ...[
              const SizedBox(height: 14),
              SizedBox(
                height: 46,
                child: FilledButton(
                  style: FilledButton.styleFrom(
                    backgroundColor: clay,
                    shape: RoundedRectangleBorder(
                      borderRadius: BorderRadius.circular(10),
                    ),
                  ),
                  onPressed: () => onOpen(unread),
                  child: Text(
                    left == items.length ? 'Start reading' : 'Continue reading',
                  ),
                ),
              ),
            ],
            for (final (part, title) in const [
              ('ai', 'AI'),
              ('more', 'More to know'),
            ])
              if (items.any((item) => item['part'] == part)) ...[
                Padding(
                  padding: const EdgeInsets.only(top: 22, bottom: 2),
                  child: Text(
                    title,
                    style: const TextStyle(fontFamily: 'serif', fontSize: 21),
                  ),
                ),
                for (final (index, item) in items.indexed)
                  if (item['part'] == part)
                    _row(
                      context,
                      item,
                      index,
                      read.contains(item['release_id']),
                    ),
              ],
            Padding(
              padding: const EdgeInsets.symmetric(vertical: 24),
              child: Column(
                children: [
                  if (left == 0) ...[
                    const CircleAvatar(
                      radius: 21,
                      backgroundColor: briefTint,
                      child: Icon(Icons.check, color: clay),
                    ),
                    const SizedBox(height: 6),
                    const Text(
                      'You’re all caught up',
                      style: TextStyle(fontFamily: 'serif', fontSize: 23),
                    ),
                  ] else
                    Text(
                      '${storyCount(left)} to go',
                      style: const TextStyle(color: muted),
                    ),
                  if (next != null)
                    Text(
                      'Next brief at ${TimeOfDay.fromDateTime(next).format(context)}',
                      style: const TextStyle(color: muted, fontSize: 12),
                    ),
                ],
              ),
            ),
          ],
          const SizedBox(height: 8),
          ReminderPanel(storage: brief.storage),
        ],
      ),
    );
  }

  Widget _row(
    BuildContext context,
    Map<String, dynamic> item,
    int index,
    bool done,
  ) {
    final why = item['why_it_matters']?.toString() ?? '';
    final date = storyDate(context, item);
    return InkWell(
      onTap: () => onOpen(item),
      child: Container(
        padding: const EdgeInsets.symmetric(vertical: 13),
        decoration: const BoxDecoration(
          border: Border(bottom: BorderSide(color: line)),
        ),
        child: Row(
          crossAxisAlignment: CrossAxisAlignment.start,
          children: [
            CircleAvatar(
              radius: 13.5,
              backgroundColor: briefTint,
              child: done
                  ? const Icon(Icons.check, size: 15, color: clay)
                  : Text(
                      '${index + 1}',
                      style: const TextStyle(
                        color: clay,
                        fontSize: 13,
                        fontWeight: FontWeight.w700,
                      ),
                    ),
            ),
            const SizedBox(width: 11),
            Expanded(
              child: Column(
                crossAxisAlignment: CrossAxisAlignment.start,
                children: [
                  Text(
                    item['title']?.toString() ?? '',
                    style: TextStyle(
                      fontFamily: 'serif',
                      fontSize: 18,
                      height: 1.18,
                      fontWeight: done ? FontWeight.w400 : FontWeight.w600,
                      color: done ? muted : ink,
                    ),
                  ),
                  const SizedBox(height: 4),
                  Text(
                    why.isEmpty ? item['summary']?.toString() ?? '' : why,
                    maxLines: 3,
                    overflow: TextOverflow.ellipsis,
                    style: const TextStyle(fontSize: 13.5, height: 1.4),
                  ),
                  const SizedBox(height: 4),
                  Text(
                    '${item['technology'] ?? ''} · ${item['earlier'] == true ? 'Earlier · ' : ''}$date',
                    style: const TextStyle(fontSize: 12, color: muted),
                  ),
                ],
              ),
            ),
          ],
        ),
      ),
    );
  }
}

class ReminderPanel extends StatefulWidget {
  const ReminderPanel({super.key, required this.storage});
  final SharedPreferences storage;
  @override
  State<ReminderPanel> createState() => _ReminderPanelState();
}

class _ReminderPanelState extends State<ReminderPanel> {
  bool busy = false;
  String? message;

  Future<void> change(Future<String?> Function() action) async {
    if (busy) return;
    setState(() => busy = true);
    String? result;
    try {
      result = await action();
    } catch (_) {
      result = 'Could not change notifications. Try again.';
    }
    if (mounted) {
      setState(() {
        busy = false;
        message = result;
      });
    }
  }

  Future<void> turnOn(int hour) {
    final time = TimeOfDay(hour: hour, minute: 0).format(context);
    return change(
      () async => await BriefReminder.enable(widget.storage, hour)
          ? 'Your brief arrives at about $time.'
          : 'Notifications are blocked. Allow them for TechWatch in your phone’s settings.',
    );
  }

  @override
  Widget build(BuildContext context) {
    final hour = BriefReminder.savedHour(widget.storage);
    return Container(
      padding: const EdgeInsets.all(15),
      decoration: BoxDecoration(
        color: const Color(0xFFFFFDFA),
        border: Border.all(color: line),
        borderRadius: BorderRadius.circular(12),
      ),
      child: Column(
        crossAxisAlignment: CrossAxisAlignment.stretch,
        children: [
          const Row(
            children: [
              Icon(Icons.notifications_none, color: clay, size: 21),
              SizedBox(width: 8),
              Text(
                'Notifications',
                style: TextStyle(fontFamily: 'serif', fontSize: 20),
              ),
            ],
          ),
          const SizedBox(height: 8),
          if (hour == null) ...[
            const Text(
              'One notification each morning when your brief is ready.',
              style: TextStyle(color: muted, height: 1.4),
            ),
            const SizedBox(height: 11),
            FilledButton(
              style: FilledButton.styleFrom(
                backgroundColor: clay,
                minimumSize: const Size.fromHeight(44),
                shape: RoundedRectangleBorder(
                  borderRadius: BorderRadius.circular(10),
                ),
              ),
              onPressed: busy ? null : () => turnOn(7),
              child: const Text('Notify me every morning'),
            ),
          ] else ...[
            Row(
              children: [
                const Expanded(child: Text('Morning Brief at')),
                DropdownButton<int>(
                  value: hour,
                  onChanged: busy ? null : (value) => turnOn(value ?? hour),
                  items: [
                    for (final value in BriefReminder.hours)
                      DropdownMenuItem(
                        value: value,
                        child: Text(
                          TimeOfDay(hour: value, minute: 0).format(context),
                        ),
                      ),
                  ],
                ),
              ],
            ),
            OutlinedButton(
              style: OutlinedButton.styleFrom(
                foregroundColor: muted,
                minimumSize: const Size.fromHeight(44),
                shape: RoundedRectangleBorder(
                  borderRadius: BorderRadius.circular(10),
                ),
              ),
              onPressed: busy
                  ? null
                  : () => change(() async {
                      await BriefReminder.disable(widget.storage);
                      return 'Notifications are off.';
                    }),
              child: const Text('Turn off notifications'),
            ),
          ],
          if (message != null)
            Padding(
              padding: const EdgeInsets.only(top: 9),
              child: Text(message!, style: const TextStyle(color: clay)),
            ),
        ],
      ),
    );
  }
}
