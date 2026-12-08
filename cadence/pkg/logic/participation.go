/*

participation.go

Implements the opt-in (reporting set) model for the MIRAGE setup phase.

MIRAGE builds its global mobility graph by averaging the mobility graphs that
users report to the aggregator:

	P_t(d_i, d_j) = (1 / |U|) * sum_{u in U} I( (d_i,d_j) in E_u )

The published evaluation assumes U is the whole node population, which is the
same as assuming that the opt-in users are a uniform random sample. This file
makes U a configurable subset, so the simulator can model partial and skewed
participation.

Three selection modes are supported:

  - uniform: every node is equally likely to report. This is the control, and
    it matches the assumption stated in the paper.
  - district_biased: nodes whose top-k districts touch a suppressed district
    report less often. This models residents of a surveilled area who withhold
    their mobility data.
  - volume_biased: nodes that visit more distinct districts report less often.
    This models wide-ranging users who feel more exposed.

Selection is deterministic for a given seed, so every run is reproducible.

*/

package logic

import (
	model "marathon-sim/datamodel"
	"math"
	"math/rand"
	"sort"
)

// SamplingMode names the rule that decides who opts in.
type SamplingMode string

const (
	SamplingUniform        SamplingMode = "uniform"
	SamplingDistrictBiased SamplingMode = "district_biased"
	SamplingVolumeBiased   SamplingMode = "volume_biased"
)

// ParticipationConfig holds the opt-in parameters for one experiment.
type ParticipationConfig struct {
	// Rate is the fraction of nodes that report, in [0,1].
	// A rate of 1.0 reproduces the published behaviour exactly.
	Rate float64

	// Mode selects the sampling rule.
	Mode SamplingMode

	// SuppressedDistricts lists the districts whose residents withhold data.
	// Only district_biased uses this field.
	SuppressedDistricts []int

	// SuppressionStrength scales how strongly a biased mode pushes a node out
	// of the reporting set, in [0,1]. A value of 0 makes every mode behave
	// like uniform, and a value of 1 excludes affected nodes outright.
	SuppressionStrength float64

	// Seed fixes the sampling draw so runs repeat.
	Seed int64

	// HighRiskP is the retention probability that high-risk nodes apply to
	// their own mobility graph. A value below the global p gives those nodes a
	// stricter privacy budget. A value of 0 disables per-user budgets.
	HighRiskP float32
}

// DefaultParticipationConfig returns the configuration that reproduces the
// published MIRAGE setup phase: everyone reports, under one shared budget.
func DefaultParticipationConfig() ParticipationConfig {
	return ParticipationConfig{
		Rate:                1.0,
		Mode:                SamplingUniform,
		SuppressionStrength: 0.0,
		Seed:                1,
		HighRiskP:           0.0,
	}
}

// IsFullParticipation reports whether the configuration leaves the baseline
// untouched. The caller uses this to skip sampling entirely.
func (c ParticipationConfig) IsFullParticipation() bool {
	return c.Rate >= 1.0
}

// normalizeMode maps an unknown or empty mode onto uniform, so a typo in a
// config file degrades to the control rather than failing a long run.
func (c ParticipationConfig) normalizeMode() SamplingMode {
	switch c.Mode {
	case SamplingDistrictBiased, SamplingVolumeBiased, SamplingUniform:
		return c.Mode
	default:
		return SamplingUniform
	}
}

// IsHighRisk reports whether a node belongs to the high-risk group, which is
// the set of nodes whose top districts touch a suppressed district.
func (c ParticipationConfig) IsHighRisk(topDistricts []int) bool {
	if len(c.SuppressedDistricts) == 0 {
		return false
	}
	suppressed := make(map[int]struct{}, len(c.SuppressedDistricts))
	for _, d := range c.SuppressedDistricts {
		suppressed[d] = struct{}{}
	}
	for _, d := range topDistricts {
		if _, ok := suppressed[d]; ok {
			return true
		}
	}
	return false
}

// inclusionWeight returns the relative propensity of one node to opt in.
// A larger weight means the node is more likely to land in the reporting set.
func (c ParticipationConfig) inclusionWeight(topDistricts []int, maxDistinct int) float64 {
	strength := c.SuppressionStrength
	if strength < 0 {
		strength = 0
	}
	if strength > 1 {
		strength = 1
	}

	switch c.normalizeMode() {

	case SamplingDistrictBiased:
		if c.IsHighRisk(topDistricts) {
			return 1.0 - strength
		}
		return 1.0

	case SamplingVolumeBiased:
		if maxDistinct <= 0 {
			return 1.0
		}
		// A node that visits more distinct districts carries more exposure,
		// so its propensity to report falls as its footprint grows.
		fraction := float64(len(topDistricts)) / float64(maxDistinct)
		return 1.0 - strength*fraction

	default:
		return 1.0
	}
}

// SelectReportingSet picks the nodes that submit a mobility graph.
//
// allNodes is the full node population. nodeTopDistricts maps each node to its
// top-k districts, which the biased modes read. The returned map marks every
// selected node with true.
//
// The function uses weighted sampling without replacement, so the requested
// rate is always met exactly. Bias changes which nodes are dropped, never how
// many.
func SelectReportingSet(
	allNodes []model.NodeId,
	nodeTopDistricts map[model.NodeId][]int,
	cfg ParticipationConfig,
) map[model.NodeId]bool {

	reporting := make(map[model.NodeId]bool, len(allNodes))

	if len(allNodes) == 0 {
		return reporting
	}

	// Full participation keeps the published behaviour byte for byte.
	if cfg.IsFullParticipation() {
		for _, id := range allNodes {
			reporting[id] = true
		}
		return reporting
	}

	rate := cfg.Rate
	if rate < 0 {
		rate = 0
	}

	target := int(math.Round(rate * float64(len(allNodes))))
	if target <= 0 {
		return reporting
	}
	if target > len(allNodes) {
		target = len(allNodes)
	}

	// Sort the population so the draw does not depend on map iteration order.
	sorted := make([]model.NodeId, len(allNodes))
	copy(sorted, allNodes)
	sort.Slice(sorted, func(i, j int) bool { return sorted[i] < sorted[j] })

	// The volume-biased mode needs the largest footprint in the population.
	maxDistinct := 0
	for _, id := range sorted {
		if n := len(nodeTopDistricts[id]); n > maxDistinct {
			maxDistinct = n
		}
	}

	rng := rand.New(rand.NewSource(cfg.Seed))

	// Efraimidis-Spirakis weighted sampling without replacement: draw a key
	// u^(1/w) for each node and keep the largest keys. A node with a smaller
	// weight tends to draw a smaller key, so it drops out more often.
	type scored struct {
		id  model.NodeId
		key float64
	}
	keys := make([]scored, 0, len(sorted))

	for _, id := range sorted {
		w := cfg.inclusionWeight(nodeTopDistricts[id], maxDistinct)

		u := rng.Float64()
		var key float64
		switch {
		case w <= 0:
			// A zero weight removes the node from contention.
			key = 0
		default:
			key = math.Pow(u, 1.0/w)
		}
		keys = append(keys, scored{id: id, key: key})
	}

	// Rank by key, and break ties on node id so the result stays stable.
	sort.Slice(keys, func(i, j int) bool {
		if keys[i].key != keys[j].key {
			return keys[i].key > keys[j].key
		}
		return keys[i].id < keys[j].id
	})

	for i := 0; i < target; i++ {
		reporting[keys[i].id] = true
	}

	return reporting
}

// FilterReportingGraphs keeps only the mobility graphs of the reporting nodes.
// The aggregator consumes the returned map, so nodes outside the reporting set
// contribute nothing to the global mobility graph. Those nodes still carry and
// forward messages, which keeps network density fixed across configurations.
func FilterReportingGraphs(
	graphs map[model.NodeId]*PrivateMobilityGraph,
	reporting map[model.NodeId]bool,
) map[model.NodeId]*PrivateMobilityGraph {

	filtered := make(map[model.NodeId]*PrivateMobilityGraph, len(reporting))
	for id, g := range graphs {
		if reporting[id] {
			filtered[id] = g
		}
	}
	return filtered
}

// ReportingStats summarizes one draw, for logging and for the results table.
type ReportingStats struct {
	TotalNodes     int
	ReportingNodes int
	HighRiskTotal  int
	HighRiskOptIn  int
}

// Summarize counts how many nodes reported overall and how many of the
// high-risk nodes reported. A district-biased draw shows a high-risk opt-in
// share well below the overall share.
func Summarize(
	allNodes []model.NodeId,
	nodeTopDistricts map[model.NodeId][]int,
	reporting map[model.NodeId]bool,
	cfg ParticipationConfig,
) ReportingStats {

	stats := ReportingStats{TotalNodes: len(allNodes)}

	for _, id := range allNodes {
		highRisk := cfg.IsHighRisk(nodeTopDistricts[id])
		if highRisk {
			stats.HighRiskTotal++
		}
		if reporting[id] {
			stats.ReportingNodes++
			if highRisk {
				stats.HighRiskOptIn++
			}
		}
	}
	return stats
}
