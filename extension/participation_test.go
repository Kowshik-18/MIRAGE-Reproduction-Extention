package logic

import (
	model "marathon-sim/datamodel"
	"testing"
)

// buildPopulation makes a synthetic population of n nodes. Nodes whose id is
// divisible by 5 are placed in district 0, which the district-biased tests use
// as the suppressed district.
func buildPopulation(n int) ([]model.NodeId, map[model.NodeId][]int) {
	nodes := make([]model.NodeId, 0, n)
	tops := make(map[model.NodeId][]int, n)

	for i := 0; i < n; i++ {
		id := model.NodeId(i)
		nodes = append(nodes, id)
		if i%5 == 0 {
			tops[id] = []int{0, 7}
		} else {
			tops[id] = []int{3, 9}
		}
	}
	return nodes, tops
}

// Full participation must select every node, which is what keeps the patched
// build identical to the published baseline.
func TestFullParticipationSelectsEveryone(t *testing.T) {
	nodes, tops := buildPopulation(200)
	cfg := DefaultParticipationConfig()

	got := SelectReportingSet(nodes, tops, cfg)

	if len(got) != len(nodes) {
		t.Fatalf("expected %d reporting nodes, got %d", len(nodes), len(got))
	}
	for _, id := range nodes {
		if !got[id] {
			t.Fatalf("node %d missing from a full participation draw", id)
		}
	}
}

// The reporting set must match the requested rate exactly, so a change in
// delivery comes from who reports rather than from a drifting sample size.
func TestParticipationRateIsExact(t *testing.T) {
	nodes, tops := buildPopulation(500)

	cases := []struct {
		rate float64
		want int
	}{
		{1.0, 500},
		{0.8, 400},
		{0.6, 300},
		{0.4, 200},
		{0.2, 100},
	}

	for _, c := range cases {
		cfg := DefaultParticipationConfig()
		cfg.Rate = c.rate

		got := SelectReportingSet(nodes, tops, cfg)
		if len(got) != c.want {
			t.Errorf("rate %.2f: expected %d reporting nodes, got %d", c.rate, c.want, len(got))
		}
	}
}

// A fixed seed must reproduce the same draw, and a different seed must not.
func TestSamplingIsDeterministic(t *testing.T) {
	nodes, tops := buildPopulation(300)

	cfg := DefaultParticipationConfig()
	cfg.Rate = 0.5
	cfg.Seed = 42

	first := SelectReportingSet(nodes, tops, cfg)
	second := SelectReportingSet(nodes, tops, cfg)

	for _, id := range nodes {
		if first[id] != second[id] {
			t.Fatalf("same seed produced different draws at node %d", id)
		}
	}

	cfg.Seed = 43
	third := SelectReportingSet(nodes, tops, cfg)

	differences := 0
	for _, id := range nodes {
		if first[id] != third[id] {
			differences++
		}
	}
	if differences == 0 {
		t.Fatal("a different seed produced an identical draw")
	}
}

// District-biased sampling must push residents of the suppressed district out
// of the reporting set, while the overall rate stays on target.
func TestDistrictBiasUnderSamplesSuppressedDistrict(t *testing.T) {
	nodes, tops := buildPopulation(500)

	cfg := DefaultParticipationConfig()
	cfg.Rate = 0.6
	cfg.Mode = SamplingDistrictBiased
	cfg.SuppressedDistricts = []int{0}
	cfg.SuppressionStrength = 0.9
	cfg.Seed = 7

	got := SelectReportingSet(nodes, tops, cfg)
	stats := Summarize(nodes, tops, got, cfg)

	if stats.ReportingNodes != 300 {
		t.Fatalf("expected 300 reporting nodes, got %d", stats.ReportingNodes)
	}
	if stats.HighRiskTotal != 100 {
		t.Fatalf("expected 100 high-risk nodes, got %d", stats.HighRiskTotal)
	}

	overallShare := float64(stats.ReportingNodes) / float64(stats.TotalNodes)
	highRiskShare := float64(stats.HighRiskOptIn) / float64(stats.HighRiskTotal)

	if highRiskShare >= overallShare {
		t.Fatalf(
			"district bias failed: high-risk opt-in %.3f is not below overall %.3f",
			highRiskShare, overallShare,
		)
	}
	t.Logf("overall opt-in %.3f, high-risk opt-in %.3f", overallShare, highRiskShare)
}

// With the suppression strength at zero, a biased mode must behave like the
// uniform control. This isolates bias from sample size.
func TestZeroStrengthMatchesUniform(t *testing.T) {
	nodes, tops := buildPopulation(400)

	uniform := DefaultParticipationConfig()
	uniform.Rate = 0.5
	uniform.Seed = 11

	biased := uniform
	biased.Mode = SamplingDistrictBiased
	biased.SuppressedDistricts = []int{0}
	biased.SuppressionStrength = 0.0

	a := SelectReportingSet(nodes, tops, uniform)
	b := SelectReportingSet(nodes, tops, biased)

	for _, id := range nodes {
		if a[id] != b[id] {
			t.Fatalf("zero strength diverged from uniform at node %d", id)
		}
	}
}

// Uniform sampling must not favour the suppressed district, which is the
// property that makes it a valid control for the biased modes.
func TestUniformDoesNotTargetDistrict(t *testing.T) {
	nodes, tops := buildPopulation(500)

	cfg := DefaultParticipationConfig()
	cfg.Rate = 0.6
	cfg.Mode = SamplingUniform
	cfg.SuppressedDistricts = []int{0}
	cfg.SuppressionStrength = 0.9
	cfg.Seed = 3

	got := SelectReportingSet(nodes, tops, cfg)
	stats := Summarize(nodes, tops, got, cfg)

	overallShare := float64(stats.ReportingNodes) / float64(stats.TotalNodes)
	highRiskShare := float64(stats.HighRiskOptIn) / float64(stats.HighRiskTotal)

	diff := highRiskShare - overallShare
	if diff < 0 {
		diff = -diff
	}
	if diff > 0.12 {
		t.Fatalf(
			"uniform sampling skewed the suppressed district: overall %.3f, high-risk %.3f",
			overallShare, highRiskShare,
		)
	}
}

// The aggregated graph must be identical whether it comes from GenerateGraph
// or from GenerateGraphFromReportingSet with every node reporting. This is the
// equivalence that protects the reproduction baseline.
func TestFullReportingMatchesOriginalAggregation(t *testing.T) {
	districts := 10
	graphs := make(map[model.NodeId]*PrivateMobilityGraph)
	reporting := make(map[model.NodeId]bool)

	for i := 0; i < 50; i++ {
		id := model.NodeId(i)
		g := NewPrivateMobilityGraph(districts)
		g.AddKDistricts([]int{i % districts, (i + 3) % districts, (i + 5) % districts})
		graphs[id] = g
		reporting[id] = true
	}

	original := NewGlobalMobilityGraph()
	original.GenerateGraph(graphs)

	patched := NewGlobalMobilityGraph()
	patched.GenerateGraphFromReportingSet(graphs, reporting)

	if original.TotalNodes != patched.TotalNodes {
		t.Fatalf("node count differs: %d vs %d", original.TotalNodes, patched.TotalNodes)
	}
	if len(original.Map) != len(patched.Map) {
		t.Fatalf("edge count differs: %d vs %d", len(original.Map), len(patched.Map))
	}
	for edge, weight := range original.Map {
		if patched.Map[edge] != weight {
			t.Fatalf("edge %v weight differs: %f vs %f", edge, weight, patched.Map[edge])
		}
	}
}

// A partial reporting set must divide by the reporting count, not the full
// population. Otherwise every weight would be biased downward by construction.
func TestPartialReportingNormalizesByReportingCount(t *testing.T) {
	districts := 6
	graphs := make(map[model.NodeId]*PrivateMobilityGraph)
	reporting := make(map[model.NodeId]bool)

	// every node carries the same single edge, so each weight must be 1.0
	// whatever share of the population reports
	for i := 0; i < 40; i++ {
		id := model.NodeId(i)
		g := NewPrivateMobilityGraph(districts)
		g.AddKDistricts([]int{1, 2})
		graphs[id] = g
		reporting[id] = i < 10
	}

	g := NewGlobalMobilityGraph()
	g.GenerateGraphFromReportingSet(graphs, reporting)

	if g.TotalNodes != 10 {
		t.Fatalf("expected denominator 10, got %d", g.TotalNodes)
	}
	if w := g.GetEdgeWeight(1, 2); w != 1.0 {
		t.Fatalf("expected weight 1.0 from a unanimous reporting set, got %f", w)
	}
}

// An empty reporting set must not divide by zero.
func TestEmptyReportingSetIsSafe(t *testing.T) {
	districts := 5
	graphs := make(map[model.NodeId]*PrivateMobilityGraph)
	for i := 0; i < 10; i++ {
		g := NewPrivateMobilityGraph(districts)
		g.AddKDistricts([]int{0, 1})
		graphs[model.NodeId(i)] = g
	}

	g := NewGlobalMobilityGraph()
	g.GenerateGraphFromReportingSet(graphs, map[model.NodeId]bool{})

	if g.TotalNodes != 0 {
		t.Fatalf("expected denominator 0, got %d", g.TotalNodes)
	}
	if w := g.GetEdgeWeight(0, 1); w != 0.0 {
		t.Fatalf("expected weight 0.0 from an empty reporting set, got %f", w)
	}
}

// FilterReportingGraphs must keep exactly the reporting nodes.
func TestFilterReportingGraphs(t *testing.T) {
	graphs := make(map[model.NodeId]*PrivateMobilityGraph)
	reporting := make(map[model.NodeId]bool)

	for i := 0; i < 20; i++ {
		graphs[model.NodeId(i)] = NewPrivateMobilityGraph(5)
		reporting[model.NodeId(i)] = i%2 == 0
	}

	filtered := FilterReportingGraphs(graphs, reporting)

	if len(filtered) != 10 {
		t.Fatalf("expected 10 filtered graphs, got %d", len(filtered))
	}
	for id := range filtered {
		if !reporting[id] {
			t.Fatalf("node %d leaked into the filtered set", id)
		}
	}
}

// The high-risk test must read the whole top-k list, not just the first entry.
func TestHighRiskDetection(t *testing.T) {
	cfg := DefaultParticipationConfig()
	cfg.SuppressedDistricts = []int{4, 8}

	if !cfg.IsHighRisk([]int{1, 4}) {
		t.Error("expected a node with district 4 in its top-k to be high risk")
	}
	if !cfg.IsHighRisk([]int{8}) {
		t.Error("expected a node with district 8 to be high risk")
	}
	if cfg.IsHighRisk([]int{1, 2, 3}) {
		t.Error("expected a node with no suppressed district to be low risk")
	}

	empty := DefaultParticipationConfig()
	if empty.IsHighRisk([]int{1, 2}) {
		t.Error("expected no high-risk nodes when no district is suppressed")
	}
}

// Volume-biased sampling must drop the wide-ranging nodes first.
func TestVolumeBiasDropsWideRangingNodes(t *testing.T) {
	nodes := make([]model.NodeId, 0, 400)
	tops := make(map[model.NodeId][]int, 400)

	// half the population visits two districts, half visits six
	for i := 0; i < 400; i++ {
		id := model.NodeId(i)
		nodes = append(nodes, id)
		if i%2 == 0 {
			tops[id] = []int{1, 2}
		} else {
			tops[id] = []int{1, 2, 3, 4, 5, 6}
		}
	}

	cfg := DefaultParticipationConfig()
	cfg.Rate = 0.5
	cfg.Mode = SamplingVolumeBiased
	cfg.SuppressionStrength = 0.9
	cfg.Seed = 5

	got := SelectReportingSet(nodes, tops, cfg)

	narrow, wide := 0, 0
	for _, id := range nodes {
		if !got[id] {
			continue
		}
		if len(tops[id]) == 2 {
			narrow++
		} else {
			wide++
		}
	}

	if wide >= narrow {
		t.Fatalf("volume bias failed: %d wide-ranging nodes reported against %d narrow", wide, narrow)
	}
	t.Logf("narrow-footprint reporting %d, wide-footprint reporting %d", narrow, wide)
}
