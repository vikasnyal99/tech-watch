part of 'main.dart';

class BriefCard extends StatelessWidget {
  const BriefCard({
    super.key,
    required this.item,
    required this.saved,
    required this.onSave,
    required this.onShare,
    required this.onSource,
    this.isStack = false,
    this.isFollowed = false,
  });

  final Map<String, dynamic> item;
  final bool saved, isStack, isFollowed;
  final VoidCallback onSave, onShare, onSource;

  void showDetails(BuildContext context) {
    Widget detail(IconData icon, String title, String value) => Padding(
      padding: const EdgeInsets.symmetric(vertical: 12),
      child: Row(
        crossAxisAlignment: CrossAxisAlignment.start,
        children: [
          Icon(icon, size: 20, color: clay),
          const SizedBox(width: 11),
          Expanded(
            child: Column(
              crossAxisAlignment: CrossAxisAlignment.start,
              children: [
                Text(
                  title,
                  style: const TextStyle(
                    fontSize: 13,
                    fontWeight: FontWeight.w700,
                  ),
                ),
                const SizedBox(height: 3),
                Text(
                  value,
                  style: const TextStyle(
                    fontSize: 13,
                    color: muted,
                    height: 1.4,
                  ),
                ),
              ],
            ),
          ),
        ],
      ),
    );
    showModalBottomSheet<void>(
      context: context,
      isScrollControlled: true,
      showDragHandle: true,
      backgroundColor: const Color(0xFFFFFDFB),
      shape: const RoundedRectangleBorder(
        borderRadius: BorderRadius.vertical(top: Radius.circular(21)),
      ),
      builder: (sheetContext) => SafeArea(
        top: false,
        child: ConstrainedBox(
          constraints: BoxConstraints(
            maxHeight: MediaQuery.sizeOf(sheetContext).height * .85,
          ),
          child: SingleChildScrollView(
            padding: const EdgeInsets.fromLTRB(20, 2, 20, 24),
            child: Column(
              crossAxisAlignment: CrossAxisAlignment.start,
              mainAxisSize: MainAxisSize.min,
              children: [
                const Text(
                  'Impact & next steps',
                  style: TextStyle(
                    fontFamily: 'serif',
                    fontSize: 28,
                    color: ink,
                  ),
                ),
                const SizedBox(height: 5),
                const Text(
                  'A practical readout for this briefing.',
                  style: TextStyle(color: muted),
                ),
                const SizedBox(height: 14),
                const Divider(),
                detail(
                  Icons.info_outline,
                  'Why it matters',
                  item['why_it_matters']?.toString() ?? '',
                ),
                const Divider(),
                detail(
                  Icons.check_box_outlined,
                  'What to check',
                  item['next_action']?.toString() ?? '',
                ),
                if (isStack && item['search_result'] != true) ...[
                  const Divider(),
                  detail(
                    Icons.person_outline,
                    "Why you're seeing this",
                    item['related_fallback'] == true
                        ? 'Related developer news; this technology may not be in your stack.'
                        : isFollowed
                        ? 'You follow ${item['technology']}. Your installed version and configuration are unknown.'
                        : 'Matches AI models. Your installed version and configuration are unknown.',
                  ),
                ],
                if ((item['source_label']?.toString() ?? '').isNotEmpty) ...[
                  const Divider(),
                  Text(
                    'Source: ${item['source_label']}',
                    style: const TextStyle(
                      color: clay,
                      fontSize: 12,
                      fontWeight: FontWeight.w700,
                    ),
                  ),
                ],
                const SizedBox(height: 17),
                SizedBox(
                  width: double.infinity,
                  child: FilledButton(
                    onPressed: () => Navigator.pop(sheetContext),
                    style: FilledButton.styleFrom(backgroundColor: clay),
                    child: const Text('Back to briefing'),
                  ),
                ),
              ],
            ),
          ),
        ),
      ),
    );
  }

  Widget mediaIcon(
    String icon,
    String label,
    VoidCallback action, {
    bool selected = false,
  }) => Semantics(
    button: true,
    label: label,
    child: Material(
      color: selected ? const Color(0xFFF8E7DC) : const Color(0xF8FFFDF9),
      borderRadius: BorderRadius.circular(8),
      elevation: 2,
      shadowColor: const Color(0x40352214),
      child: InkWell(
        onTap: action,
        borderRadius: BorderRadius.circular(8),
        child: SizedBox(
          width: 36,
          height: 36,
          child: Center(
            child: WebIcon(icon, size: 19, color: selected ? clay : ink),
          ),
        ),
      ),
    ),
  );

  Widget sourceButton(String source) {
    if (item['source_url'] == null) {
      return Container(
        padding: const EdgeInsets.symmetric(horizontal: 8, vertical: 6),
        decoration: BoxDecoration(
          color: const Color(0xD95D5047),
          borderRadius: BorderRadius.circular(6),
        ),
        child: const Text(
          'Sample only',
          style: TextStyle(color: Colors.white, fontSize: 10),
        ),
      );
    }
    return ConstrainedBox(
      constraints: const BoxConstraints(maxWidth: 145),
      child: Material(
        color: const Color(0xF8FFFDF9),
        borderRadius: BorderRadius.circular(6),
        elevation: 2,
        shadowColor: const Color(0x40352214),
        child: InkWell(
          onTap: onSource,
          borderRadius: BorderRadius.circular(6),
          child: Container(
            constraints: const BoxConstraints(minHeight: 31),
            padding: const EdgeInsets.symmetric(horizontal: 7, vertical: 3),
            decoration: BoxDecoration(
              border: Border.all(color: const Color(0xFFE2D4CA)),
              borderRadius: BorderRadius.circular(6),
            ),
            child: Column(
              mainAxisSize: MainAxisSize.min,
              children: [
                Text(
                  source,
                  maxLines: 1,
                  overflow: TextOverflow.ellipsis,
                  style: const TextStyle(
                    color: Color(0xCC9F3A1C),
                    fontSize: 8,
                    height: 1.05,
                  ),
                ),
                const Row(
                  mainAxisSize: MainAxisSize.min,
                  children: [
                    Text(
                      'Read source',
                      style: TextStyle(
                        color: Color(0xFF9F3A1C),
                        fontSize: 9,
                        fontWeight: FontWeight.w700,
                        height: 1.05,
                      ),
                    ),
                    SizedBox(width: 2),
                    Icon(Icons.north_east, size: 9, color: Color(0xFF9F3A1C)),
                  ],
                ),
              ],
            ),
          ),
        ),
      ),
    );
  }

  Widget impactButton(BuildContext context) => InkWell(
    onTap: () => showDetails(context),
    borderRadius: BorderRadius.circular(7),
    child: Container(
      height: 25,
      padding: const EdgeInsets.symmetric(horizontal: 6),
      decoration: BoxDecoration(
        color: const Color(0xFFFFF9F5),
        border: Border.all(color: const Color(0xFFDCBAA7)),
        borderRadius: BorderRadius.circular(7),
      ),
      child: const Row(
        mainAxisSize: MainAxisSize.min,
        children: [
          Icon(Icons.info_outline, size: 15, color: clay),
          SizedBox(width: 4),
          Text(
            'Impact & actions',
            style: TextStyle(
              color: clay,
              fontSize: 10,
              fontWeight: FontWeight.w700,
            ),
          ),
        ],
      ),
    ),
  );

  @override
  Widget build(BuildContext context) => LayoutBuilder(
    builder: (context, size) {
      final fictional = item['fictional'] == true;
      final source = fictional
          ? 'Fictional example'
          : item['source_label']?.toString() ?? 'Official source';
      final kind = item['importance'] == 110
          ? 'Breaking'
          : item['type']?.toString() ?? 'Update';
      final typeLabel = kind.isEmpty
          ? 'Update'
          : '${kind[0].toUpperCase()}${kind.substring(1)}';
      // On the shortest phones the words need the room more than the artwork.
      final artHeight = size.maxHeight < 400
          ? 60.0
          : ((size.maxWidth - 12) / 2.5)
                .clamp(82.0, (size.maxHeight * .30).clamp(82.0, 145.0))
                .toDouble();
      final small = size.maxHeight < 470;
      return Container(
        padding: const EdgeInsets.all(6),
        decoration: BoxDecoration(
          gradient: const LinearGradient(
            begin: Alignment.topLeft,
            end: Alignment.bottomRight,
            colors: [Colors.white, Color(0xFFFFFEFC), Color(0xFFFDF8F2)],
          ),
          border: Border.all(color: const Color(0xFFEAE0D9)),
          borderRadius: BorderRadius.circular(13),
          boxShadow: const [
            BoxShadow(
              color: Color(0x1351351C),
              blurRadius: 20,
              offset: Offset(0, 5),
            ),
          ],
        ),
        child: Column(
          crossAxisAlignment: CrossAxisAlignment.start,
          children: [
            SizedBox(
              height: artHeight,
              width: double.infinity,
              child: ClipRRect(
                borderRadius: BorderRadius.circular(9),
                child: Stack(
                  fit: StackFit.expand,
                  children: [
                    const ColoredBox(color: Color(0xFFF6F1EC)),
                    briefingImage(item),
                    Positioned(
                      top: 7,
                      right: 7,
                      child: Row(
                        children: [
                          mediaIcon(
                            'saved',
                            saved ? 'Remove saved briefing' : 'Save briefing',
                            onSave,
                            selected: saved,
                          ),
                          const SizedBox(width: 5),
                          mediaIcon('share', 'Share briefing', onShare),
                        ],
                      ),
                    ),
                  ],
                ),
              ),
            ),
            const SizedBox(height: 7),
            Expanded(
              child: FittedBox(
                fit: BoxFit.scaleDown,
                alignment: Alignment.topLeft,
                child: SizedBox(
                  width: size.maxWidth - 14,
                  child: Padding(
                    padding: const EdgeInsets.symmetric(horizontal: 2),
                    child: Column(
                      crossAxisAlignment: CrossAxisAlignment.start,
                      mainAxisSize: MainAxisSize.min,
                      children: [
                        FittedBox(
                          fit: BoxFit.scaleDown,
                          alignment: Alignment.centerLeft,
                          child: Row(
                            mainAxisSize: MainAxisSize.min,
                            children: [
                              impactButton(context),
                              const SizedBox(width: 5),
                              Container(
                                height: 25,
                                padding: const EdgeInsets.symmetric(
                                  horizontal: 7,
                                ),
                                alignment: Alignment.center,
                                decoration: BoxDecoration(
                                  color: const Color(0xFFF8E7DC),
                                  borderRadius: BorderRadius.circular(7),
                                ),
                                child: Text(
                                  fictional ? '$typeLabel · sample' : typeLabel,
                                  style: const TextStyle(
                                    color: clay,
                                    fontSize: 10,
                                    fontWeight: FontWeight.w700,
                                  ),
                                ),
                              ),
                              if (item['search_result'] == true) ...[
                                const SizedBox(width: 5),
                                Text(
                                  item['result_label']?.toString() ??
                                      'Search result',
                                  style: const TextStyle(
                                    color: muted,
                                    fontSize: 10,
                                  ),
                                ),
                              ] else if (item['latest_fallback'] == true ||
                                  item['related_fallback'] == true) ...[
                                const SizedBox(width: 5),
                                Text(
                                  item['related_fallback'] == true
                                      ? 'Related news'
                                      : 'Earlier',
                                  style: const TextStyle(
                                    color: muted,
                                    fontSize: 10,
                                    fontWeight: FontWeight.w600,
                                  ),
                                ),
                              ],
                              if (isStack &&
                                  item['related_fallback'] != true &&
                                  item['search_result'] != true)
                                const SizedBox(width: 5),
                              if (isStack &&
                                  item['related_fallback'] != true &&
                                  item['search_result'] != true)
                                Container(
                                  height: 25,
                                  padding: const EdgeInsets.symmetric(
                                    horizontal: 7,
                                  ),
                                  alignment: Alignment.center,
                                  decoration: BoxDecoration(
                                    color: const Color(0xFFF5ECE5),
                                    borderRadius: BorderRadius.circular(7),
                                  ),
                                  child: Text(
                                    isFollowed
                                        ? 'You follow ${item['technology']}'
                                        : 'Matches AI models',
                                    style: const TextStyle(
                                      color: Color(0xFF654536),
                                      fontSize: 10,
                                      fontWeight: FontWeight.w700,
                                    ),
                                  ),
                                ),
                            ],
                          ),
                        ),
                        const SizedBox(height: 5),
                        Text(
                          item['title']?.toString() ?? '',
                          style: TextStyle(
                            fontFamily: 'serif',
                            fontSize: small ? 22 : 25,
                            fontWeight: FontWeight.w700,
                            height: 1.04,
                            letterSpacing: -.5,
                            color: ink,
                          ),
                        ),
                        if (fictional) ...[
                          const SizedBox(height: 3),
                          const Text(
                            'Illustrative example — not a live notice.',
                            style: TextStyle(color: muted, fontSize: 11),
                          ),
                        ],
                        const SizedBox(height: 6),
                        Text(
                          item['summary']?.toString() ?? '',
                          style: TextStyle(
                            fontSize: small ? 12.5 : 14,
                            height: 1.32,
                            color: const Color(0xFF3D3834),
                          ),
                        ),
                      ],
                    ),
                  ),
                ),
              ),
            ),
            Padding(
              padding: const EdgeInsets.fromLTRB(2, 8, 0, 3),
              child: Row(
                crossAxisAlignment: CrossAxisAlignment.end,
                mainAxisAlignment: MainAxisAlignment.spaceBetween,
                children: [
                  Flexible(child: sourceButton(source)),
                  Padding(
                    padding: const EdgeInsets.fromLTRB(10, 0, 6, 4),
                    child: Text(
                      storyDate(context, item),
                      style: const TextStyle(color: muted, fontSize: 12),
                    ),
                  ),
                ],
              ),
            ),
          ],
        ),
      );
    },
  );
}
