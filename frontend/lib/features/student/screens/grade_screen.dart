import 'dart:async';
import 'dart:math' as math;

import 'package:fl_chart/fl_chart.dart';
import 'package:flutter/material.dart';
import 'package:flutter_riverpod/flutter_riverpod.dart';
import 'package:go_router/go_router.dart';
import 'package:intl/intl.dart';

import '../../../core/api/api_client.dart';
import '../../../core/api/websocket_client.dart';
import '../../../core/models/grade.dart';
import '../../../core/theme/app_theme.dart';
import '../../../core/utils/constants.dart';
import '../../../core/utils/responsive.dart';
import '../../../core/widgets/error_view.dart';
import '../../auth/providers/auth_provider.dart';
import '../providers/student_provider.dart';
import '../widgets/student_scaffold.dart';
import '../../../core/widgets/school_logo.dart';
import '../../../core/security/screen_security.dart';
import '../../../core/utils/marks.dart';
import '../../../core/providers/school_subjects_provider.dart';

// File-level DateFormat cache — creating these objects is expensive;
// sharing one instance per format pattern avoids repeated allocations.
final _fmtDMon = DateFormat('d MMM');
final _fmtDMonY = DateFormat('d MMM yyyy');

class StudentGradeScreen extends StatelessWidget {
  const StudentGradeScreen({super.key});

  @override
  Widget build(BuildContext context) {
    // Fees and marks: not capturable. See ScreenSecurity.
    return SecureScreen(child: _buildBody(context));
  }

  Widget _buildBody(BuildContext context) {
    final width = MediaQuery.of(context).size.width;

    // Beside the side menu, three columns need about 1320: on a tablet or a
    // half-width window "Online" was stacked one letter per line.
    if (width >= 900 && width < 1320) {
      return DefaultTabController(
        length: 3,
        child: StudentScaffold(
          wideContent: true,
          body: Padding(
            padding: const EdgeInsets.all(24),
            child: Column(
              crossAxisAlignment: CrossAxisAlignment.stretch,
              children: [
                const _SectionHeader(title: 'Grades', icon: Icons.star_outline),
                const SizedBox(height: 12),
                Container(
                  decoration: BoxDecoration(
                    color: AppColors.primary,
                    borderRadius: BorderRadius.circular(10),
                  ),
                  child: TabBar(
                    labelColor: Colors.white,
                    unselectedLabelColor: Colors.white60,
                    indicatorColor: AppColors.accent,
                    tabs: const [
                      Tab(text: 'Online Tests'),
                      Tab(text: 'Offline Tests'),
                      Tab(text: 'Analysis'),
                    ],
                  ),
                ),
                const Expanded(
                  child: TabBarView(
                    children: [
                      _OnlineGradesTab(),
                      _OfflineGradesTab(),
                      _AnalysisTab(),
                    ],
                  ),
                ),
              ],
            ),
          ),
        ),
      );
    }

    if (width >= 1320) {
      return const StudentScaffold(
        // Three-column layout needs the full browser width — opt out of the
        // scaffold's default 600 px phone-shaped centre column.
        wideContent: true,
        body: Padding(
          padding: EdgeInsets.symmetric(horizontal: 24, vertical: 24),
          child: Row(
            crossAxisAlignment: CrossAxisAlignment.start,
            children: [
              // Column 1 — Online Tests
              Expanded(
                child: Column(
                  crossAxisAlignment: CrossAxisAlignment.stretch,
                  children: [
                    _SectionHeader(title: 'Online Tests', icon: Icons.computer_outlined),
                    SizedBox(height: 12),
                    Expanded(child: _OnlineGradesTab()),
                  ],
                ),
              ),
              SizedBox(width: 16),
              // Column 2 — Offline Tests
              Expanded(
                child: Column(
                  crossAxisAlignment: CrossAxisAlignment.stretch,
                  children: [
                    _SectionHeader(title: 'Offline Tests', icon: Icons.print_outlined),
                    SizedBox(height: 12),
                    Expanded(child: _OfflineGradesTab()),
                  ],
                ),
              ),
              SizedBox(width: 16),
              // Column 3 — Analysis
              Expanded(
                child: Column(
                  crossAxisAlignment: CrossAxisAlignment.stretch,
                  children: [
                    _SectionHeader(title: 'Analysis', icon: Icons.bar_chart_outlined),
                    SizedBox(height: 12),
                    Expanded(child: _AnalysisTab()),
                  ],
                ),
              ),
            ],
          ),
        ),
      );
    }

    return DefaultTabController(
      length: 3,
      child: StudentScaffold(
        appBar: AppBar(
          title: const Text('My Grades'),
          actions: [
            Padding(
              padding: const EdgeInsets.only(right: 12),
              child: Container(
                width: 32, height: 32,
                decoration: BoxDecoration(color: Colors.white, borderRadius: BorderRadius.circular(6)),
                padding: const EdgeInsets.all(3),
                child: SchoolLogo(fit: BoxFit.contain),
              ),
            ),
          ],
          bottom:       TabBar(
            labelColor: Colors.white,
            unselectedLabelColor: Colors.white60,
            indicatorColor: AppColors.accent,
            tabs: const [
              Tab(text: 'Online Tests'),
              Tab(text: 'Offline Tests'),
              Tab(text: 'Analysis'),
            ],
          ),
        ),
        body: const TabBarView(
          children: [
            _OnlineGradesTab(),
            _OfflineGradesTab(),
            _AnalysisTab(),
          ],
        ),
      ),
    );
  }
}

// ─── Web section header ───────────────────────────────────────────────────────

class _SectionHeader extends StatelessWidget {
  final String title;
  final IconData icon;
  const _SectionHeader({required this.title, required this.icon});

  @override
  Widget build(BuildContext context) {
    return Row(
      children: [
        Container(
          padding: const EdgeInsets.all(8),
          decoration: BoxDecoration(
            color: AppColors.primary.withValues(alpha: 0.1),
            borderRadius: BorderRadius.circular(10),
          ),
          child: Icon(icon, size: 18, color: AppColors.primary),
        ),
        const SizedBox(width: 12),
        Text(
          title,
          style: const TextStyle(
            fontSize: 18,
            fontWeight: FontWeight.w700,
            color: AppColors.textPrimary,
          ),
        ),
        const SizedBox(width: 16),
        const Expanded(child: Divider()),
      ],
    );
  }
}

// ─── Online Grades Tab ────────────────────────────────────────────────────────

class _OnlineGradesTab extends ConsumerStatefulWidget {
  const _OnlineGradesTab();

  @override
  ConsumerState<_OnlineGradesTab> createState() => _OnlineGradesTabState();
}

class _OnlineGradesTabState extends ConsumerState<_OnlineGradesTab> {
  static const int _pageSize = 50;
  String? _filterSubject;
  List<GradeModel> _allGrades = [];
  bool _isLoadingMore = false;
  bool _hasMore = false;

  void _onSubjectChanged(String? v) {
    setState(() {
      _filterSubject = v;
      _allGrades = [];
      _hasMore = false;
    });
  }

  Future<void> _loadMore() async {
    if (_isLoadingMore) return;
    setState(() => _isLoadingMore = true);
    try {
      final api = ref.read(apiClientProvider);
      final raw = await api.getStudentGrades(
        subject: _filterSubject,
        gradeType: 'online',
        skip: _allGrades.length,
      );
      final newGrades = raw
          .map((e) => GradeModel.fromJson(e as Map<String, dynamic>))
          .toList();
      if (mounted) {
        setState(() {
          _allGrades.addAll(newGrades);
          _hasMore = newGrades.length >= _pageSize;
          _isLoadingMore = false;
        });
      }
    } catch (_) {
      if (mounted) setState(() => _isLoadingMore = false);
    }
  }

  @override
  Widget build(BuildContext context) {
    final gradesAsync = ref.watch(studentOnlineGradesProvider(_filterSubject));

    // Sync _allGrades on every fresh data arrival — covers both cold load
    // and cache hits (ref.listen alone misses the cached case).
    if (!_isLoadingMore) {
      gradesAsync.whenData((grades) {
        _allGrades = grades;
        _hasMore = false; // the provider loads every page
      });
    }

    return _GradesTabBody(
      gradesAsync: gradesAsync.whenData((_) => _allGrades),
      filterSubject: _filterSubject,
      onSubjectChanged: _onSubjectChanged,
      onRefresh: () => ref.refresh(studentOnlineGradesProvider(_filterSubject).future),
      hasMore: _hasMore,
      isLoadingMore: _isLoadingMore,
      onLoadMore: _loadMore,
      buildCard: (g) => _GradeCard(
        grade: g,
        onTap: g.testId != null
            ? () => context
                .push('${RouteNames.studentDashboard}/tests/${g.testId}/review')
            : null,
      ),
    );
  }
}

// ─── Offline Grades Tab ───────────────────────────────────────────────────────

class _OfflineGradesTab extends ConsumerStatefulWidget {
  const _OfflineGradesTab();

  @override
  ConsumerState<_OfflineGradesTab> createState() => _OfflineGradesTabState();
}

class _OfflineGradesTabState extends ConsumerState<_OfflineGradesTab> {
  static const int _pageSize = 50;
  String? _filterSubject;
  List<GradeModel> _allGrades = [];
  bool _isLoadingMore = false;
  bool _hasMore = false;
  StreamSubscription<Map<String, dynamic>>? _wsSub;

  @override
  void initState() {
    super.initState();
    WidgetsBinding.instance.addPostFrameCallback((_) => _connectWebSocket());
  }

  void _connectWebSocket() {
    final auth = ref.read(authProvider);
    final userId = auth.userId;
    final token = auth.token;
    if (userId == null || token == null) return;
    final ws = ref.read(webSocketClientProvider);
    final stream = ws.connect(userId, token);
    _wsSub = stream.listen((event) {
      final eventType = event['event'] as String?;
      if (eventType == 'grade_added' || eventType == 'offline_grade_added') {
        ref.invalidate(studentOfflineGradesProvider);
      }
    });
  }

  @override
  void dispose() {
    _wsSub?.cancel();
    super.dispose();
  }

  void _onSubjectChanged(String? v) {
    setState(() {
      _filterSubject = v;
      _allGrades = [];
      _hasMore = false;
    });
  }

  Future<void> _loadMore() async {
    if (_isLoadingMore) return;
    setState(() => _isLoadingMore = true);
    try {
      final api = ref.read(apiClientProvider);
      final raw = await api.getStudentGrades(
        subject: _filterSubject,
        gradeType: 'offline',
        skip: _allGrades.length,
      );
      final newGrades = raw
          .map((e) => GradeModel.fromJson(e as Map<String, dynamic>))
          .toList();
      if (mounted) {
        setState(() {
          _allGrades.addAll(newGrades);
          _hasMore = newGrades.length >= _pageSize;
          _isLoadingMore = false;
        });
      }
    } catch (_) {
      if (mounted) setState(() => _isLoadingMore = false);
    }
  }

  @override
  Widget build(BuildContext context) {
    final gradesAsync = ref.watch(studentOfflineGradesProvider(_filterSubject));

    // Sync _allGrades on every fresh data arrival — covers both cold load
    // and cache hits (ref.listen alone misses the cached case).
    if (!_isLoadingMore) {
      gradesAsync.whenData((grades) {
        _allGrades = grades;
        _hasMore = false; // the provider loads every page
      });
    }

    return _GradesTabBody(
      gradesAsync: gradesAsync.whenData((_) => _allGrades),
      filterSubject: _filterSubject,
      onSubjectChanged: _onSubjectChanged,
      onRefresh: () =>
          ref.refresh(studentOfflineGradesProvider(_filterSubject).future),
      emptyMessage: 'No offline test grades yet.',
      emptySubMessage: 'Grades entered by your teacher will appear here.',
      hasMore: _hasMore,
      isLoadingMore: _isLoadingMore,
      onLoadMore: _loadMore,
      buildCard: (g) => _GradeCard(grade: g),
    );
  }
}

// ─── Analysis Tab ─────────────────────────────────────────────────────────────

class _AnalysisTab extends ConsumerStatefulWidget {
  const _AnalysisTab();

  @override
  ConsumerState<_AnalysisTab> createState() => _AnalysisTabState();
}

class _AnalysisTabState extends ConsumerState<_AnalysisTab> {
  String _testType = 'online'; // 'online' | 'offline'
  String? _subject;

  @override
  Widget build(BuildContext context) {
    // Only fetch when subject is selected
    final gradesAsync = _subject == null
        ? null
        : (_testType == 'online'
            ? ref.watch(studentOnlineGradesProvider(_subject))
            : ref.watch(studentOfflineGradesProvider(_subject)));

    final content = Column(
        crossAxisAlignment: CrossAxisAlignment.stretch,
        children: [
          // ── Filters ─────────────────────────────────────────────────
          Container(
            decoration: mindForgeCardDecoration(),
            padding: EdgeInsets.all(R.sp(context, 16, min: 12, max: 20)),
            child: Column(
              crossAxisAlignment: CrossAxisAlignment.start,
              children: [
                const Text('Select Filters',
                    style: TextStyle(
                        fontWeight: FontWeight.bold, fontSize: 14)),
                const SizedBox(height: 12),

                // Test type toggle
                Row(
                  children: [
                    const Text('Type:',
                        style: TextStyle(
                            fontSize: 13,
                            color: AppColors.textSecondary)),
                    const SizedBox(width: 12),
                    Expanded(
                      child: SegmentedButton<String>(
                        segments: const [
                          ButtonSegment(
                              value: 'online',
                              label: Text('Online'),
                              icon: Icon(Icons.computer, size: 14)),
                          ButtonSegment(
                              value: 'offline',
                              label: Text('Offline'),
                              icon: Icon(Icons.print_outlined, size: 14)),
                        ],
                        selected: {_testType},
                        onSelectionChanged: (s) =>
                            setState(() => _testType = s.first),
                        style: ButtonStyle(
                          textStyle: WidgetStateProperty.all(
                              const TextStyle(fontSize: 12)),
                        ),
                      ),
                    ),
                  ],
                ),

                const SizedBox(height: 12),

                // Subject dropdown
                DropdownButtonFormField<String?>(
                  // A long name or subject overflowed the field on a phone (2026-12-17).
                  isExpanded: true,
                  initialValue: _subject,
                  decoration: const InputDecoration(
                    labelText: 'Subject',
                    isDense: true,
                    contentPadding:
                        EdgeInsets.symmetric(horizontal: 12, vertical: 10),
                  ),
                  items: [
                    const DropdownMenuItem(
                        value: null, child: Text('Select a subject…')),
                    ...subjectNames(ref.watch(schoolSubjectsProvider)).map((s) =>
                        DropdownMenuItem(value: s, child: Text(s))),
                  ],
                  onChanged: (v) => setState(() => _subject = v),
                ),
              ],
            ),
          ),

          const SizedBox(height: 16),

          // ── Chart / Prompt ───────────────────────────────────────────
          if (_subject == null)
            Container(
              height: R.vh(context, 33),
              decoration: mindForgeCardDecoration(),
              child: const Center(
                child: Column(
                  mainAxisAlignment: MainAxisAlignment.center,
                  children: [
                    Icon(Icons.bar_chart_outlined,
                        size: 56, color: AppColors.textMuted),
                    SizedBox(height: 12),
                    Text('Select a subject to see your progress',
                        style: TextStyle(
                            fontSize: 14,
                            color: AppColors.textSecondary)),
                  ],
                ),
              ),
            )
          else if (gradesAsync != null)
            gradesAsync.when(
              loading: () => SizedBox(
                  height: R.vh(context, 33),
                  child: const Center(child: CircularProgressIndicator())),
              error: (e, _) => ErrorView(
                error: e,
                onRetry: () => _testType == 'online'
                    ? ref.invalidate(studentOnlineGradesProvider(_subject))
                    : ref.invalidate(studentOfflineGradesProvider(_subject)),
              ),
              data: (grades) {
                // Sort chronologically
                final sorted = [...grades]
                  ..sort((a, b) => a.createdAt.compareTo(b.createdAt));

                if (sorted.isEmpty) {
                  return Container(
                    height: R.vh(context, 33),
                    decoration: mindForgeCardDecoration(),
                    child: Center(
                      child: Column(
                        mainAxisAlignment: MainAxisAlignment.center,
                        children: [
                          const Icon(Icons.search_off,
                              size: 48, color: AppColors.textMuted),
                          const SizedBox(height: 12),
                          Text(
                            'No $_testType test grades for $_subject yet.',
                            textAlign: TextAlign.center,
                            style: const TextStyle(
                                color: AppColors.textSecondary,
                                fontSize: 14),
                          ),
                        ],
                      ),
                    ),
                  );
                }

                return Column(
                  children: [
                    _ProgressChart(
                        grades: sorted, subject: _subject!, type: _testType),
                    const SizedBox(height: 16),
                    _SummaryStats(grades: sorted),
                    const SizedBox(height: 16),
                    _RecentList(grades: sorted.reversed.toList()),
                  ],
                );
              },
            ),
        ],
    );

    return SingleChildScrollView(
      padding: EdgeInsets.fromLTRB(R.sp(context, 16, min: 12, max: 20), R.sp(context, 16, min: 12, max: 20), R.sp(context, 16, min: 12, max: 20), R.sp(context, 24, min: 16, max: 28)),
      child: content,
    );
  }
}

// ─── Progress Line Chart ──────────────────────────────────────────────────────

class _ProgressChart extends StatelessWidget {
  final List<GradeModel> grades;
  final String subject;
  final String type;

  const _ProgressChart(
      {required this.grades, required this.subject, required this.type});

  @override
  Widget build(BuildContext context) {
    final spots = grades.asMap().entries.map((e) {
      return FlSpot(e.key.toDouble(), e.value.percentage);
    }).toList();

    final avg = marksPercent(grades.map((g) => (obtained: g.marksObtained, max: g.maxMarks)));
    final lineColor = avg >= 75
        ? AppColors.success
        : avg >= 50
            ? AppColors.warning
            : AppColors.error;

    return Container(
      decoration: mindForgeCardDecoration(),
      padding: EdgeInsets.fromLTRB(R.sp(context, 8, min: 6, max: 12), R.sp(context, 16, min: 12, max: 20), R.sp(context, 12, min: 8, max: 16), R.sp(context, 10, min: 8, max: 14)),
      child: Column(
        crossAxisAlignment: CrossAxisAlignment.start,
        children: [
          Padding(
            padding: const EdgeInsets.only(left: 8, bottom: 12),
            child: Row(
              children: [
                      Icon(Icons.show_chart,
                    color: AppColors.primary, size: 18),
                const SizedBox(width: 6),
                Expanded(
                  child: Text(
                    '$subject · ${type == 'online' ? 'Online' : 'Offline'} Tests',
                    style: const TextStyle(
                        fontWeight: FontWeight.bold, fontSize: 14),
                    overflow: TextOverflow.ellipsis,
                  ),
                ),
              ],
            ),
          ),
          SizedBox(
            height: R.fluid(context, 200, min: 170, max: 240),
            child: LineChart(
              LineChartData(
                minY: 0,
                maxY: 100,
                minX: grades.length > 1 ? -0.3 : -0.5,
                maxX: grades.length > 1 ? grades.length - 0.7 : 0.5,
                clipData: const FlClipData.all(),
                gridData: FlGridData(
                  show: true,
                  drawVerticalLine: false,
                  horizontalInterval: 25,
                  getDrawingHorizontalLine: (v) => FlLine(
                    color: AppColors.divider,
                    strokeWidth: 1,
                    dashArray: v == 75 ? null : [4, 4],
                  ),
                ),
                borderData: FlBorderData(show: false),
                titlesData: FlTitlesData(
                  leftTitles: AxisTitles(
                    sideTitles: SideTitles(
                      showTitles: true,
                      interval: 25,
                      reservedSize: R.fluid(context, 36, min: 32, max: 42),
                      getTitlesWidget: (v, _) => Text(
                        '${v.toInt()}%',
                        style: const TextStyle(
                            fontSize: 10, color: AppColors.textMuted),
                      ),
                    ),
                  ),
                  bottomTitles: AxisTitles(
                    sideTitles: SideTitles(
                      showTitles: true,
                      interval: math.max(1, (grades.length / 5).ceilToDouble()),
                      reservedSize: R.fluid(context, 26, min: 22, max: 32),
                      getTitlesWidget: (v, _) {
                        // The chart also asks for labels at its padded ends
                        // (minX -0.3, maxX n-0.7); toInt() truncated those
                        // onto the first and last test, so their dates
                        // printed twice and the last ran off the card.
                        if ((v - v.roundToDouble()).abs() > 0.001) {
                          return const SizedBox.shrink();
                        }
                        final idx = v.round();
                        if (idx < 0 || idx >= grades.length) {
                          return const SizedBox.shrink();
                        }
                        return Padding(
                          padding: const EdgeInsets.only(top: 4),
                          child: Text(
                            _fmtDMon.format(grades[idx].createdAt),
                            style: const TextStyle(
                                fontSize: 9, color: AppColors.textMuted),
                          ),
                        );
                      },
                    ),
                  ),
                  topTitles: const AxisTitles(
                      sideTitles: SideTitles(showTitles: false)),
                  rightTitles: const AxisTitles(
                      sideTitles: SideTitles(showTitles: false)),
                ),
                // 75% passing threshold line
                extraLinesData: ExtraLinesData(
                  horizontalLines: [
                    HorizontalLine(
                      y: 75,
                      color: AppColors.success.withValues(alpha: 0.5),
                      strokeWidth: 1.5,
                      dashArray: [6, 4],
                      label: HorizontalLineLabel(
                        show: true,
                        alignment: Alignment.topRight,
                        labelResolver: (_) => '75%',
                        style: const TextStyle(
                            fontSize: 9, color: AppColors.success),
                      ),
                    ),
                  ],
                ),
                lineBarsData: [
                  // Main score line
                  LineChartBarData(
                    spots: spots,
                    isCurved: grades.length > 2,
                    curveSmoothness: 0.35,
                    color: lineColor,
                    barWidth: 2.5,
                    dotData: FlDotData(
                      show: true,
                      getDotPainter: (spot, _, __, ___) =>
                          FlDotCirclePainter(
                        radius: 4,
                        color: lineColor,
                        strokeWidth: 1.5,
                        strokeColor: Colors.white,
                      ),
                    ),
                    belowBarData: BarAreaData(
                      show: true,
                      color: lineColor.withValues(alpha: 0.08),
                    ),
                  ),
                  // Average line
                  LineChartBarData(
                    spots: [
                      FlSpot(0, avg),
                      FlSpot((grades.length - 1).toDouble(), avg),
                    ],
                    isCurved: false,
                    color: AppColors.primary.withValues(alpha: 0.4),
                    barWidth: 1.5,
                    dashArray: [6, 4],
                    dotData: const FlDotData(show: false),
                  ),
                ],
                lineTouchData: LineTouchData(
                  touchTooltipData: LineTouchTooltipData(
                    getTooltipColor: (_) =>
                        AppColors.cardBackground,
                    getTooltipItems: (spots) => spots.map((s) {
                      if (s.barIndex == 1) return null; // skip avg line
                      final g = grades[s.x.toInt()];
                      return LineTooltipItem(
                        '${g.percentage.toStringAsFixed(1)}%\n',
                        TextStyle(
                            color: lineColor,
                            fontWeight: FontWeight.bold,
                            fontSize: 12),
                        children: [
                          TextSpan(
                            text:
                                '${fmtMarks(g.marksObtained)}/${fmtMarks(g.maxMarks)} marks\n${_fmtDMon.format(g.createdAt)}',
                            style: const TextStyle(
                                color: AppColors.textSecondary,
                                fontSize: 10,
                                fontWeight: FontWeight.normal),
                          ),
                        ],
                      );
                    }).toList(),
                  ),
                ),
              ),
            ),
          ),

          // Legend
          const SizedBox(height: 8),
          Row(
            mainAxisAlignment: MainAxisAlignment.center,
            children: [
              _ChartLegend(color: lineColor, label: 'Score'),
              SizedBox(width: R.sp(context, 12, min: 8, max: 16)),
              _ChartLegend(
                  color: AppColors.primary.withValues(alpha: 0.4),
                  label: 'Average',
                  dashed: true),
              SizedBox(width: R.sp(context, 12, min: 8, max: 16)),
              _ChartLegend(
                  color: AppColors.success.withValues(alpha: 0.5),
                  label: '75% pass mark',
                  dashed: true),
            ],
          ),
        ],
      ),
    );
  }
}

class _ChartLegend extends StatelessWidget {
  final Color color;
  final String label;
  final bool dashed;
  const _ChartLegend(
      {required this.color, required this.label, this.dashed = false});

  @override
  Widget build(BuildContext context) {
    return Row(
      children: [
        Container(
          width: 20,
          height: 2.5,
          decoration: BoxDecoration(
            color: color,
            borderRadius: BorderRadius.circular(2),
          ),
        ),
        const SizedBox(width: 4),
        Text(label,
            style: TextStyle(
                fontSize: R.fs(context, 10, min: 9, max: 12),
                color: AppColors.textMuted)),
      ],
    );
  }
}

// ─── Summary stats ────────────────────────────────────────────────────────────

class _SummaryStats extends StatelessWidget {
  final List<GradeModel> grades;
  final double avg;
  final double best;
  final double lowest;

  _SummaryStats({required this.grades})
      : avg = marksPercent(grades.map((g) => (obtained: g.marksObtained, max: g.maxMarks))),
        best = grades.fold(double.negativeInfinity, (m, g) => g.percentage > m ? g.percentage : m),
        lowest = grades.fold(double.infinity, (m, g) => g.percentage < m ? g.percentage : m);

  @override
  Widget build(BuildContext context) {

    final avgColor = avg >= 75
        ? AppColors.success
        : avg >= 50
            ? AppColors.warning
            : AppColors.error;

    return Container(
      decoration: mindForgeCardDecoration(),
      padding: EdgeInsets.all(R.sp(context, 16, min: 12, max: 20)),
      child: Column(
        crossAxisAlignment: CrossAxisAlignment.start,
        children: [
          const Text('Summary',
              style:
                  TextStyle(fontWeight: FontWeight.bold, fontSize: 14)),
          SizedBox(height: R.sp(context, 12, min: 8, max: 16)),
          Row(
            mainAxisAlignment: MainAxisAlignment.spaceAround,
            children: [
              _StatBox(
                  label: 'Average',
                  value: '${avg.toStringAsFixed(1)}%',
                  color: avgColor),
              _StatBox(
                  label: 'Best',
                  value: '${best.toStringAsFixed(1)}%',
                  color: AppColors.success),
              _StatBox(
                  label: 'Lowest',
                  value: '${lowest.toStringAsFixed(1)}%',
                  color: AppColors.error),
              _StatBox(
                  label: 'Tests',
                  value: '${grades.length}',
                  color: AppColors.primary),
            ],
          ),
          SizedBox(height: R.sp(context, 12, min: 8, max: 16)),
          // Trend description
          Row(
            children: [
              Icon(
                grades.length >= 2 &&
                        grades.last.percentage >
                            grades.first.percentage
                    ? Icons.trending_up
                    : grades.length >= 2 &&
                            grades.last.percentage <
                                grades.first.percentage
                        ? Icons.trending_down
                        : Icons.trending_flat,
                color: grades.length >= 2 &&
                        grades.last.percentage > grades.first.percentage
                    ? AppColors.success
                    : grades.length >= 2 &&
                            grades.last.percentage <
                                grades.first.percentage
                        ? AppColors.error
                        : AppColors.textMuted,
                size: 18,
              ),
              const SizedBox(width: 6),
              Text(
                grades.length < 2
                    ? 'Only one test recorded'
                    : grades.last.percentage > grades.first.percentage
                        ? 'Improving trend — keep it up!'
                        : grades.last.percentage <
                                grades.first.percentage
                            ? 'Declining trend — needs attention'
                            : 'Stable performance',
                style: const TextStyle(
                    fontSize: 12, color: AppColors.textSecondary),
              ),
            ],
          ),
        ],
      ),
    );
  }
}

class _StatBox extends StatelessWidget {
  final String label;
  final String value;
  final Color color;
  const _StatBox(
      {required this.label, required this.value, required this.color});

  @override
  Widget build(BuildContext context) {
    return Column(
      children: [
        Text(value,
            style: TextStyle(
                fontSize: R.fs(context, 20, min: 16, max: 24),
                fontWeight: FontWeight.bold,
                color: color)),
        const SizedBox(height: 2),
        Text(label,
            style: TextStyle(
                fontSize: R.fs(context, 11, min: 9, max: 13),
                color: AppColors.textSecondary)),
      ],
    );
  }
}

// ─── Recent entries list ──────────────────────────────────────────────────────

class _RecentList extends StatelessWidget {
  final List<GradeModel> grades;
  const _RecentList({required this.grades});

  @override
  Widget build(BuildContext context) {
    final shown = grades.take(5).toList();
    return Container(
      decoration: mindForgeCardDecoration(),
      padding: EdgeInsets.all(R.sp(context, 14, min: 10, max: 18)),
      child: Column(
        crossAxisAlignment: CrossAxisAlignment.start,
        children: [
          const Text('Recent Tests',
              style:
                  TextStyle(fontWeight: FontWeight.bold, fontSize: 14)),
          const SizedBox(height: 12),
          ...shown.map((g) {
            final pctColor = g.percentage >= 75
                ? AppColors.success
                : g.percentage >= 50
                    ? AppColors.warning
                    : AppColors.error;
            return Padding(
              padding: const EdgeInsets.only(bottom: 10),
              child: Row(
                children: [
                  Expanded(
                    child: Column(
                      crossAxisAlignment: CrossAxisAlignment.start,
                      children: [
                        Text(g.chapter,
                            style: TextStyle(
                                fontSize: R.fs(context, 13, min: 11, max: 15),
                                fontWeight: FontWeight.w600),
                            overflow: TextOverflow.ellipsis),
                        Text(
                          _fmtDMonY.format(g.createdAt),
                          style: TextStyle(
                              fontSize: R.fs(context, 11, min: 9, max: 13),
                              color: AppColors.textMuted),
                        ),
                      ],
                    ),
                  ),
                  Column(
                    crossAxisAlignment: CrossAxisAlignment.end,
                    children: [
                      Text(
                        '${fmtMarks(g.marksObtained)}/${fmtMarks(g.maxMarks)}',
                        style: TextStyle(
                            fontWeight: FontWeight.bold,
                            fontSize: R.fs(context, 13, min: 11, max: 15)),
                      ),
                      Text(
                        '${g.percentage.toStringAsFixed(1)}%',
                        style: TextStyle(
                            fontSize: R.fs(context, 12, min: 10, max: 14),
                            color: pctColor,
                            fontWeight: FontWeight.bold),
                      ),
                    ],
                  ),
                ],
              ),
            );
          }),
        ],
      ),
    );
  }
}

// ─── Shared tab body ──────────────────────────────────────────────────────────

class _GradesTabBody extends ConsumerWidget {
  final AsyncValue<List<GradeModel>> gradesAsync;
  final String? filterSubject;
  final ValueChanged<String?> onSubjectChanged;
  final Future<void> Function() onRefresh;
  final Widget Function(GradeModel g) buildCard;
  final String emptyMessage;
  final String emptySubMessage;
  final bool hasMore;
  final bool isLoadingMore;
  final VoidCallback? onLoadMore;

  const _GradesTabBody({
    required this.gradesAsync,
    required this.filterSubject,
    required this.onSubjectChanged,
    required this.onRefresh,
    required this.buildCard,
    this.emptyMessage = 'No grade records yet.',
    this.emptySubMessage = 'Grades will appear here once available.',
    this.hasMore = false,
    this.isLoadingMore = false,
    this.onLoadMore,
  });

  Widget _buildList(BuildContext context, List<GradeModel> grades) {
    if (grades.isEmpty) {
      final emptyContent = Column(
        mainAxisAlignment: MainAxisAlignment.center,
        children: [
          const Icon(Icons.grade_outlined, size: 56, color: AppColors.textMuted),
          const SizedBox(height: 16),
          Text(emptyMessage, style: const TextStyle(fontSize: 15, color: AppColors.textSecondary)),
          const SizedBox(height: 6),
          Padding(
            padding: const EdgeInsets.symmetric(horizontal: 40),
            child: Text(emptySubMessage, textAlign: TextAlign.center,
                style: const TextStyle(fontSize: 13, color: AppColors.textMuted)),
          ),
        ],
      );
      return Center(child: emptyContent);
    }

    return RefreshIndicator(
      onRefresh: onRefresh,
      child: ListView.separated(
        padding: EdgeInsets.fromLTRB(R.sp(context, 16, min: 12, max: 20), 8, R.sp(context, 16, min: 12, max: 20), MediaQuery.of(context).padding.bottom + 16),
        itemCount: grades.length + (hasMore ? 1 : 0),
        separatorBuilder: (_, __) => const SizedBox(height: 8),
        itemBuilder: (ctx, i) {
          if (i == grades.length) {
            return Padding(
              padding: const EdgeInsets.symmetric(vertical: 12),
              child: isLoadingMore
                  ? const Center(child: CircularProgressIndicator())
                  : OutlinedButton(onPressed: onLoadMore, child: const Text('Load More')),
            );
          }
          final g = grades[i];
          return buildCard(g);
        },
      ),
    );
  }

  @override
  Widget build(BuildContext context, WidgetRef ref) {
    final dropdown = Padding(
      padding: const EdgeInsets.fromLTRB(16, 12, 16, 4),
      child: DropdownButtonFormField<String?>(
        // A long name or subject overflowed the field on a phone (2026-12-17).
        isExpanded: true,
        initialValue: filterSubject,
        decoration: const InputDecoration(
          labelText: 'Filter by Subject',
          isDense: true,
          contentPadding: EdgeInsets.symmetric(horizontal: 12, vertical: 10),
        ),
        items: [
          const DropdownMenuItem(value: null, child: Text('All Subjects')),
          ...subjectNames(ref.watch(schoolSubjectsProvider)).map((s) => DropdownMenuItem(value: s, child: Text(s))),
        ],
        onChanged: onSubjectChanged,
      ),
    );

    final listContent = gradesAsync.when(
      loading: () => const Center(child: CircularProgressIndicator()),
      error: (e, _) => ErrorView(error: e, onRetry: () => onRefresh()),
      data: (grades) => _buildList(context, grades),
    );

    return Column(
      children: [
        dropdown,
        Expanded(child: listContent),
      ],
    );
  }
}

// ─── Grade card ───────────────────────────────────────────────────────────────

class _GradeCard extends StatelessWidget {
  final GradeModel grade;
  final VoidCallback? onTap;

  const _GradeCard({
    required this.grade,
    this.onTap,
  });

  Color get _pctColor {
    if (grade.percentage >= 75) return AppColors.success;
    if (grade.percentage >= 50) return AppColors.warning;
    return AppColors.error;
  }

  @override
  Widget build(BuildContext context) {
    return InkWell(
      onTap: onTap,
      borderRadius: BorderRadius.circular(16),
      child: Container(
        decoration: mindForgeCardDecoration(),
        padding: EdgeInsets.all(R.sp(context, 14, min: 10, max: 18)),
        child: Column(
          crossAxisAlignment: CrossAxisAlignment.start,
          children: [
            Row(
              children: [
                Expanded(
                  child: Column(
                    crossAxisAlignment: CrossAxisAlignment.start,
                    children: [
                      Text(grade.subject,
                          style: TextStyle(
                              fontWeight: FontWeight.bold,
                              fontSize: R.fs(context, 15, min: 13, max: 17)),
                          overflow: TextOverflow.ellipsis),
                      Text(grade.chapter,
                          style:
                              Theme.of(context).textTheme.bodySmall),
                    ],
                  ),
                ),
                Column(
                  crossAxisAlignment: CrossAxisAlignment.end,
                  children: [
                    Text(
                      '${fmtMarks(grade.marksObtained)}/${fmtMarks(grade.maxMarks)}',
                      style: TextStyle(
                          fontWeight: FontWeight.bold,
                          fontSize: R.fs(context, 15, min: 13, max: 17)),
                    ),
                    Text(
                      grade.missed
                        ? 'Missed'
                        : '${grade.percentage.toStringAsFixed(1)}%',
                      style: TextStyle(
                          color: _pctColor,
                          fontWeight: FontWeight.bold),
                    ),
                  ],
                ),
              ],
            ),
            const SizedBox(height: 10),
            ClipRRect(
              borderRadius: BorderRadius.circular(4),
              child: LinearProgressIndicator(
                value: grade.percentage / 100,
                backgroundColor: AppColors.divider,
                valueColor:
                    AlwaysStoppedAnimation<Color>(_pctColor),
                minHeight: 6,
              ),
            ),
            // Class High/Low come from the whole class that took this test;
            // for grades not tied to a test there's no cohort, so the row is
            // hidden rather than showing the student's own score (#19).
            if (grade.classHigh != null && grade.classLow != null) ...[
              const SizedBox(height: 8),
              SizedBox(
                width: double.infinity,
                // Wraps under each other in a narrow card or with large text.
                child: Wrap(
                  alignment: WrapAlignment.spaceBetween,
                  spacing: 12,
                  children: [
                    Text('Class High: ${grade.classHigh!.toStringAsFixed(1)}%',
                        style: TextStyle(
                            fontSize: R.fs(context, 11, min: 9, max: 13),
                            color: AppColors.success)),
                    Text('Class Low: ${grade.classLow!.toStringAsFixed(1)}%',
                        style: TextStyle(
                            fontSize: R.fs(context, 11, min: 9, max: 13),
                            color: AppColors.error)),
                  ],
                ),
              ),
            ],
            if (onTap != null) ...[
              const SizedBox(height: 8),
                    Row(
                mainAxisAlignment: MainAxisAlignment.end,
                children: [
                  Icon(Icons.visibility_outlined,
                      size: 13, color: AppColors.primary),
                  const SizedBox(width: 4),
                  Text('Tap to review test',
                      style: TextStyle(
                          fontSize: 11,
                          color: AppColors.primary,
                          fontWeight: FontWeight.w500)),
                ],
              ),
            ],
          ],
        ),
      ),
    );
  }
}
