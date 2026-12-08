package logic

/*

participation_measure_test.go

Measures how the opt-in rate and the opt-in bias distort the global mobility
graph, using the real YJMob100K trace that ships with the artifact.

This harness runs the setup phase alone. It builds districts with the
simulator's own k-means code, builds every node's mobility graph with the
simulator's own code, and then aggregates that population under different
reporting sets. It does not run the message-passing simulation, so it answers
the graph-level question in seconds rather than hours.

Two errors are reported against the full-participation graph:

	L1   - the mean absolute weight error over the union of edges
	Linf - the largest absolute weight error on any single edge

The suppressed-district columns restrict the same errors to the edges that
touch a suppressed district, which is where a targeted failure shows up.

Run with:

	go test ./pkg/logic -run TestMeasureParticipationError -v

*/

import (
	"bufio"
	"encoding/csv"
	"fmt"
	"math"
	model "marathon-sim/datamodel"
	"os"
	"path/filepath"
	"sort"
	"strconv"
	"testing"

	logger "github.com/sirupsen/logrus"
)

const (
	japanTrace     = "../../marathon-mobility-data/japan/data/dataset_mini/yjmob100k-dataset2-first-500-nodes.csv"
	measureEveryNth = 20 // subsample events per node to keep k-means quick
	measureDistricts = 100
	measureKMeansIters = 20
	measureK         = 2
	measureP         = 0.65
)

// loadJapanEvents reads the shipped trace into per-node event slices.
func loadJapanEvents(t *testing.T) map[model.NodeId][]model.Event {
	t.Helper()

	path := filepath.Clean(japanTrace)
	file, err := os.Open(path)
	if err != nil {
		t.Skipf("trace not available at %s: %v", path, err)
	}
	defer file.Close()

	reader := csv.NewReader(bufio.NewReaderSize(file, 1<<20))
	reader.ReuseRecord = true

	header, err := reader.Read()
	if err != nil {
		t.Fatalf("reading header: %v", err)
	}
	if len(header) < 5 {
		t.Fatalf("unexpected header %v", header)
	}

	events := make(map[model.NodeId][]model.Event)
	perNodeSeen := make(map[model.NodeId]int)

	for {
		record, err := reader.Read()
		if err != nil {
			break
		}
		uid, err1 := strconv.Atoi(record[0])
		x, err2 := strconv.ParseFloat(record[3], 64)
		y, err3 := strconv.ParseFloat(record[4], 64)
		if err1 != nil || err2 != nil || err3 != nil {
			continue
		}

		id := model.NodeId(uid)
		perNodeSeen[id]++
		if perNodeSeen[id]%measureEveryNth != 0 {
			continue
		}

		events[id] = append(events[id], model.Event{
			DatasetName: "japan",
			Node:        id,
			X:           x,
			Y:           y,
			Z:           0,
		})
	}

	if len(events) == 0 {
		t.Fatal("no events loaded from the trace")
	}
	return events
}

// graphError compares two global mobility graphs over the union of their
// edges. restrict, when non-nil, keeps only the edges that touch one of its
// districts.
func graphError(a, b *GlobalMobilityGraph, restrict map[int]struct{}) (l1 float64, linf float64, counted int) {
	union := make(map[Edge]struct{}, len(a.Map)+len(b.Map))
	for e := range a.Map {
		union[e] = struct{}{}
	}
	for e := range b.Map {
		union[e] = struct{}{}
	}

	for e := range union {
		if restrict != nil {
			_, hit1 := restrict[e.District1]
			_, hit2 := restrict[e.District2]
			if !hit1 && !hit2 {
				continue
			}
		}
		diff := math.Abs(float64(a.GetEdgeWeight(e.District1, e.District2)) -
			float64(b.GetEdgeWeight(e.District1, e.District2)))
		l1 += diff
		if diff > linf {
			linf = diff
		}
		counted++
	}

	if counted > 0 {
		l1 /= float64(counted)
	}
	return l1, linf, counted
}

// loadTDriveEvents reads the shipped T-Drive taxi traces. Each file holds one
// taxi, with rows of the form: id,timestamp,longitude,latitude.
func loadTDriveEvents(t *testing.T) map[model.NodeId][]model.Event {
	t.Helper()

	dir := filepath.Clean("../../marathon-mobility-data/tdrive-small")
	entries, err := os.ReadDir(dir)
	if err != nil {
		t.Skipf("tdrive traces not available at %s: %v", dir, err)
	}

	events := make(map[model.NodeId][]model.Event)

	for _, entry := range entries {
		if entry.IsDir() || filepath.Ext(entry.Name()) != ".txt" {
			continue
		}

		file, err := os.Open(filepath.Join(dir, entry.Name()))
		if err != nil {
			continue
		}

		reader := csv.NewReader(bufio.NewReaderSize(file, 1<<16))
		reader.ReuseRecord = true
		reader.FieldsPerRecord = -1

		seen := 0
		for {
			record, err := reader.Read()
			if err != nil {
				break
			}
			if len(record) < 4 {
				continue
			}
			uid, err1 := strconv.Atoi(record[0])
			lon, err2 := strconv.ParseFloat(record[2], 64)
			lat, err3 := strconv.ParseFloat(record[3], 64)
			if err1 != nil || err2 != nil || err3 != nil {
				continue
			}

			seen++
			if seen%measureEveryNth != 0 {
				continue
			}

			id := model.NodeId(uid)
			events[id] = append(events[id], model.Event{
				DatasetName: "tdrive",
				Node:        id,
				X:           lon,
				Y:           lat,
				Z:           0,
			})
		}
		file.Close()
	}

	if len(events) == 0 {
		t.Fatal("no events loaded from the tdrive traces")
	}
	return events
}

func TestMeasureParticipationError(t *testing.T) {
	runParticipationMeasurement(t, "japan", loadJapanEvents(t))
}

func TestMeasureParticipationErrorTDrive(t *testing.T) {
	runParticipationMeasurement(t, "tdrive", loadTDriveEvents(t))
}

func TestMeasureParticipationErrorK4K6(t *testing.T) {
	japanEvents := loadJapanEvents(t)
	tdriveEvents := loadTDriveEvents(t)
	for _, k := range []int{4, 6} {
		runParticipationMeasurementWithK(t, "japan", japanEvents, k, fmt.Sprintf("japan_k%d", k))
		runParticipationMeasurementWithK(t, "tdrive", tdriveEvents, k, fmt.Sprintf("tdrive_k%d", k))
	}
}

func runParticipationMeasurement(t *testing.T, datasetName string, nodeEvents map[model.NodeId][]model.Event) {
	runParticipationMeasurementWithK(t, datasetName, nodeEvents, measureK, datasetName)
}

func runParticipationMeasurementWithK(t *testing.T, datasetName string, nodeEvents map[model.NodeId][]model.Event, kVal int, outSuffix string) {
	log := logger.New()
	log.SetLevel(logger.ErrorLevel)

	t.Logf("loaded %d nodes from the %s trace (k=%d)", len(nodeEvents), datasetName, kVal)

	// build districts with the simulator's own clustering
	ml := &MirageLogic{
		log:              log,
		DatasetName:      datasetName,
		DistrictsAmount:  measureDistricts,
		p:                measureP,
		k:                kVal,
		KMeansIterations: measureKMeansIters,
		NodeTopDistricts: make(map[model.NodeId][]int),
		Participation:    DefaultParticipationConfig(),
	}
	ml.Districts = GenerateDistricts(nodeEvents, measureDistricts, log, measureKMeansIters)
	ml.NodeMostFrequentDistrict = make(map[model.NodeId]int)
	t.Logf("generated %d districts", len(ml.Districts))

	// build every node's mobility graph once, with the real code path
	nodeMG := make(map[model.NodeId]*PrivateMobilityGraph, len(nodeEvents))
	topDistricts := make(map[model.NodeId][]int, len(nodeEvents))
	allNodes := make([]model.NodeId, 0, len(nodeEvents))

	for id, events := range nodeEvents {
		_, nonPrivate, tops := GeneratePrivateMobilityGraph(events, kVal, ml)
		nodeMG[id] = nonPrivate
		topDistricts[id] = tops
		allNodes = append(allNodes, id)
	}
	sort.Slice(allNodes, func(i, j int) bool { return allNodes[i] < allNodes[j] })

	// the reference graph: every node reports
	reference := NewGlobalMobilityGraph()
	full := make(map[model.NodeId]bool, len(allNodes))
	for _, id := range allNodes {
		full[id] = true
	}
	reference.GenerateGraphFromReportingSet(nodeMG, full)
	t.Logf("reference graph: %d edges over %d reporting nodes", len(reference.Map), reference.TotalNodes)

	// pick the five districts that the most nodes call home, and suppress them
	popularity := make(map[int]int)
	for _, tops := range topDistricts {
		for _, d := range tops {
			popularity[d]++
		}
	}
	type districtCount struct {
		id    int
		count int
	}
	ranked := make([]districtCount, 0, len(popularity))
	for d, c := range popularity {
		ranked = append(ranked, districtCount{d, c})
	}
	sort.Slice(ranked, func(i, j int) bool {
		if ranked[i].count != ranked[j].count {
			return ranked[i].count > ranked[j].count
		}
		return ranked[i].id < ranked[j].id
	})

	suppressed := make([]int, 0, 5)
	for i := 0; i < 5 && i < len(ranked); i++ {
		suppressed = append(suppressed, ranked[i].id)
	}
	suppressedSet := make(map[int]struct{}, len(suppressed))
	for _, d := range suppressed {
		suppressedSet[d] = struct{}{}
	}
	t.Logf("suppressed districts: %v", suppressed)

	rates := []float64{1.0, 0.8, 0.6, 0.4, 0.2}
	modes := []SamplingMode{SamplingUniform, SamplingDistrictBiased, SamplingVolumeBiased}
	seeds := []int64{1, 2, 3}

	out, err := os.Create("../../results/participation_graph_error_" + outSuffix + ".csv")
	if err != nil {
		t.Logf("could not open results file, printing only: %v", err)
	}
	var writer *csv.Writer
	if out != nil {
		defer out.Close()
		writer = csv.NewWriter(out)
		defer writer.Flush()
		writer.Write([]string{
			"mode", "rate", "seed", "reporting_nodes", "high_risk_optin", "high_risk_total",
			"edges", "l1_all", "linf_all", "l1_suppressed", "linf_suppressed",
		})
	}

	t.Logf("%-16s %6s %5s %9s %11s %11s %13s %13s",
		"mode", "rate", "seed", "reporting", "L1(all)", "Linf(all)", "L1(suppr)", "Linf(suppr)")

	for _, mode := range modes {
		for _, rate := range rates {
			// full participation is identical in every mode
			if rate >= 1.0 && mode != SamplingUniform {
				continue
			}

			for _, seed := range seeds {
				cfg := DefaultParticipationConfig()
				cfg.Rate = rate
				cfg.Mode = mode
				cfg.SuppressedDistricts = suppressed
				cfg.SuppressionStrength = 0.9
				cfg.Seed = seed

				reporting := SelectReportingSet(allNodes, topDistricts, cfg)
				stats := Summarize(allNodes, topDistricts, reporting, cfg)

				g := NewGlobalMobilityGraph()
				g.GenerateGraphFromReportingSet(nodeMG, reporting)

				l1All, linfAll, _ := graphError(reference, g, nil)
				l1Sup, linfSup, _ := graphError(reference, g, suppressedSet)

				t.Logf("%-16s %6.2f %5d %9d %11.5f %11.5f %13.5f %13.5f",
					mode, rate, seed, stats.ReportingNodes, l1All, linfAll, l1Sup, linfSup)

				if writer != nil {
					writer.Write([]string{
						string(mode),
						fmt.Sprintf("%.2f", rate),
						strconv.FormatInt(seed, 10),
						strconv.Itoa(stats.ReportingNodes),
						strconv.Itoa(stats.HighRiskOptIn),
						strconv.Itoa(stats.HighRiskTotal),
						strconv.Itoa(len(g.Map)),
						fmt.Sprintf("%.6f", l1All),
						fmt.Sprintf("%.6f", linfAll),
						fmt.Sprintf("%.6f", l1Sup),
						fmt.Sprintf("%.6f", linfSup),
					})
				}

				// full participation must reproduce the reference exactly
				if rate >= 1.0 && (l1All != 0 || linfAll != 0) {
					t.Errorf("full participation drifted from the reference: L1=%f Linf=%f", l1All, linfAll)
				}
			}
		}
	}
}
