#ifndef KARYOGRAM_H
#define KARYOGRAM_H

#include <cairo/cairo.h>

#include <string>
#include <vector>
#include <utility>
#include <map>
#include <set>
#include <algorithm>

#include "SDDtypes.h"
#include "SDRtypes.h"
#include "KaryogramViewer.h"

namespace radikaryo
{

struct RGB                                      // Use to define chromosome colors using Red, Green, and Blue codes.
{
    double r;
    double g;
    double b;
};


struct PaintedSegment
{
    double startFraction;                       // Position along new strand as fraction of total length
    double endFraction;
    RGB color;                                  // Color of original chromosome this segment came from
    bool hasCentromere;                         // Does the centromere exist in this segment
    bool isReversed;                            // Check for inversions to draw chevron inversion marker.
    bool isSecondHomolog;                       // Fragment came from the second homolog: its stretch of chromosome outline is dashed. White gaps inherit from a neighbour.
    double centromereStartFraction;
    double centromereEndFraction;
    bool insideInversion = false;               // White gap of a long deletion inside an inverted segment: one chevron spans the reversed pieces on both sides of it
    int oldStrandID = -1;                       // Original strand and positions (Mbp) of the piece, used to find pieces moved within their own chromosome. -1 = not known/white gap
    double oldStartPosition = 0.0;
    double oldEndPosition = 0.0;
};


enum class ChromosomeLayout                     // Determine how the user passed the chromosome sizes to modify karyogram plotting logic.
{
    NON_HOMOLOGOUS,       			// 1,2,3,...,22,Y,X
    ADJACENT_HOMOLOGS,    			// 1,1,2,2,...,22,22,Y,X
    SPLIT_HOMOLOGS        			// 1,2,...,22,1,2,...,22,Y,X
};


enum class KaryogramFormat                      // Image format for karyogram output (files or in-memory).
{
    PNG,                                        // Raster image, identical to the PNG files written to disk.
    SVG                                         // Vector image: stays sharp at any zoom level, used by the web viewer.
};


struct CentromerePosition                       // Centromere start and end positions of one chromosome, with the length of the chromosome they were measured on.
{
    std::string chromosome;                     // 1-22, X, Y
    long long start;                            // Start position in base pairs
    long long end;                              // End position in base pairs
    long long length;                           // Length of the whole reference chromosome in base pairs, to scale the centromere to the file's chromosome size

};

struct CytobandPosition                         // One cytoband, for the cytoband strip of the zoomed homolog view; acen bands also give the centromere.
{
    std::string chromosome;                     // 1-22, X, Y
    long long start;                            // Start position in base pairs
    long long end;                              // End position in base pairs
    std::string name;                           // Band name without the chromosome, e.g. "p36.33"
    std::string stain;                          // Giemsa stain: gneg, gpos25, gpos50, gpos75, gpos100, acen, gvar or stalk
};

struct GenomeAnnotation                         // Centromeres and cytobands of a genome, per chromosome name ("1", "2", ..., "X", "Y"), used to draw karyograms.
{                                               // Empty (the default): every chromosome gets a generic centromere at 49-51% of its length and no cytobands.
    std::map<std::string, CentromerePosition> centromeres;              // Centromere span and the chromosome length it was measured on
    std::map<std::string, std::vector<CytobandPosition>> cytobands;     // Bands from the p-arm end, for the zoomed homolog view only
    std::string name;                                                   // Genome shown in the detailed view's title, e.g. "T2T-CHM13v2.0 (hs1)"; empty: not shown

    // Sets startFraction and endFraction to the chromosome's centromere as fractions of its length, so it scales to the chromosome size
    // given in the SDD/SDR file. A centromere with no reference length (a centromere file given without cytobands for that chromosome) is
    // taken in bp along the file's chromosome, fileLengthBp, and clamped to it. Returns false and leaves both untouched when there is no
    // usable centromere for that chromosome.
    bool centromereFractions(const std::string& chromosome, double fileLengthBp, double& startFraction, double& endFraction) const
    {
        const auto found = centromeres.find(chromosome);
        if (found == centromeres.end() || found->second.end <= found->second.start)
        {
            return false;
        }
        const double length = (found->second.length > 0) ? static_cast<double>(found->second.length) : fileLengthBp;
        if (length <= 0.0)
        {
            return false;
        }
        const double start = std::clamp(static_cast<double>(found->second.start) / length, 0.0, 1.0);
        const double end = std::clamp(static_cast<double>(found->second.end) / length, 0.0, 1.0);
        if (end <= start)
        {
            return false;
        }
        startFraction = start;
        endFraction = end;
        return true;
    }

    // Gives every chromosome that has cytobands but no centromere yet the centromere of its acen bands: from the start of its first acen band
    // to the end of its last one, measured on a chromosome as long as the end of its last band. Alters only centromeres; chromosomes without
    // acen bands are left without one (they get the generic centromere).
    void centromeresFromAcenBands()
    {
        for (const auto& [chromosome, bands] : cytobands)
        {
            if (centromeres.count(chromosome) > 0)
            {
                continue;
            }

            CentromerePosition centromere{chromosome, -1, -1, 0};

            for (const CytobandPosition& band : bands)
            {
                centromere.length = std::max(centromere.length, band.end);

                if (band.stain == "acen")
                {
                    centromere.start = (centromere.start < 0) ? band.start : std::min(centromere.start, band.start);
                    centromere.end = std::max(centromere.end, band.end);
                }
            }

            if (centromere.start >= 0 && centromere.end > centromere.start)
            {
                centromeres[chromosome] = centromere;
            }
        }
    }

    // True when the zoomed homolog view can draw cytobands beside this chromosome.
    bool hasCytobands(const std::string& chromosome) const
    {
        const auto found = cytobands.find(chromosome);
        return found != cytobands.end() && !found->second.empty();
    }
};

// The built-in human genome builds: UCSC cytoband tables kept in KaryogramLayout.cpp, centromeres taken from their acen bands.
enum class HumanGenomeBuild
{
    T2T_CHM13v2,        // T2T-CHM13v2.0 (UCSC hs1), -k --hs1
    GRCh38,             // GRCh38 (UCSC hg38), -k --hg38
    GRCh37              // GRCh37 (UCSC hg19), -k --hg19
};

// The cytobands of one built-in human build, with centromeres from their acen bands. Without a build: T2T-CHM13v2.0, as drawn by -k --hs1
// and by the bool humanGenome overloads of the Karyogram class.
const GenomeAnnotation& humanGenomeAnnotation(HumanGenomeBuild build = HumanGenomeBuild::T2T_CHM13v2);

// Reading UCSC-style centromere and cytoband files (KaryogramLayout.cpp). Both read tab-separated, comma-separated or space-separated text:
// '#' lines and a header row are skipped, the chromosome is the first field starting with "chr" (else the first field), and the next two
// fields are its start and end in bp. Only chromosomes chr1..chrN, chrX and chrY (the "chr" is optional) are kept; other contigs (chrM,
// chrUn_..., chr1_..._random, alt and fix patches) are skipped. Problems are printed to std::cerr; false means the file gave nothing usable.

// Fills annotation.centromeres from a centromere file (e.g. UCSC centromeres.txt). Several rows for one chromosome are merged into one span,
// from the smallest start to the largest end. The centromeres have no reference length, so they are taken in bp along the SDD/SDR chromosome.
bool loadCentromereFile(const std::string& path, GenomeAnnotation& annotation);

// Fills annotation.cytobands from a cytoband file (UCSC cytoBand.txt: chrom, chromStart, chromEnd, name, gieStain), each chromosome's
// bands sorted from the p-arm end. Unknown stains are drawn as gneg.
bool loadCytobandFile(const std::string& path, GenomeAnnotation& annotation);

// Builds the annotation for -k -u from exactly one of the user's files (the other path empty). A centromere file sets only the centromeres
// (in bp along the SDD/SDR chromosome) and draws no cytobands. A cytoband file sets the cytobands and, from their acen bands, the centromeres,
// both scaled to the SDD/SDR chromosome size (reference length = end of the last band). Returns false if no file, both files, or a file failed.
bool loadUserGenomeAnnotation(const std::string& centromerePath, const std::string& cytobandPath, GenomeAnnotation& annotation);

// Traces (does not stroke or fill) the outline of a karyogram chromosome bar: a capsule width x height at x, y with a centromere notch on
// both sides at each height in pinchCentersY, ends rounded or flat. Defined in KaryogramLayout.cpp.
void traceChromosomeOutline(cairo_t* cr, double x, double y, double width, double height, bool roundTop, bool roundBottom,
                            const std::vector<double>& pinchCentersY);




struct KaryogramLabelRegion                     // Where a chromosome label was drawn, so the web viewer can make it clickable.
{
    std::string label;                          // Text drawn under the chromosome, e.g. "Chr 5", "Chr X" or "Chr Y".
    double x;                                   // Bounding box of the label, in image pixels (same units as the PNG/SVG).
    double y;
    double width;
    double height;
    std::vector<int> oldStrandIDs;              // Chromosome(s) drawn in this slot: SDR original strand IDs or SDD data Field 3 chromosome numbers.
                                                // Homolog 1 first, then homolog 2 for homologous layouts.
    std::vector<int> newStrandIDs;              // SDR slots after X and Y (multi-chromosome acentric pieces and ecDNA): the records drawn there. Their label's
                                                // summary lists the mutations those records are part of, instead of per chromosome; empty for other labels.
    std::string title;                          // Name of such a slot, the same as its zoomed view's title, e.g. "Acentric piece chr1-chr2*"; empty otherwise.
    std::vector<int> emptyStrandIDs;            // SDR: those of oldStrandIDs whose slot is left empty because all of the chromosome's material is drawn in other
                                                // slots; their summary lists nothing, the events show on the slots that draw the material.
};


// Use Karyogram for all illustrations of chromosome damages
class Karyogram
{
public:

    bool generateSDDkaryogram(				// Function that generates the overall Karyogram structure and calls individual functions to draw each chromosome based on sizes.
        const std::vector<double>& chromosomeSizes,	// Use to scale the chromosome heights and convert to number of pixels on the Karyogram.
	const std::vector<double>& cellCyclePhase, 	// Look at SDD header 'Cell cycle phase' to determine if chromosomes should be replicated or not in the final karyogram.
	const std::vector<double>& doseOrFluence,	// Look at SDD header for dose or fluence to be summarized in Karyogram.
	const std::vector<int>& incidentParticles,	// Look at SDD header for 'Incident Particles' to be summarized in karyogram.
	const std::vector<Exposure>& exposures,		// Loop through Exposures object to label chromosome IDs onto the karyogram
	bool humanGenome,				// -k --hs1 (true): T2T-CHM13v2.0 centromeres, and cytobands in the zoomed view. -k -m (false): metacentric centromeres at 49-51% of each chromosome, no cytobands.
        const std::string& outputFilename,		// Specify generic output file name combining the input file prefix with the suffix "_karyogram.png"
        KaryogramFormat format = KaryogramFormat::PNG	// File format: PNG by default, or SVG (vector image, e.g. for "_karyogram.svg").
    );

    bool generateSDRkaryogram(				// Function to generate the karyogram of the rearrangements in an SDR file
	const SDRmasterHeader& masterHeader,		// One master header per SDR file containing most importantly the sizes of the original chromosomes before mutations
	const SDRsubHeader& subHeader,			// One subheader per cell in the SDR file, iterate through each subheader for each cell
	bool humanGenome,				// -k --hs1 (true): T2T-CHM13v2.0 centromeres and cytobands. -k -m (false): metacentric centromeres, no cytobands.
	const std::string& outputFilename,		// Output file names for the summary file and the karyogram drawing.
	KaryogramFormat format = KaryogramFormat::PNG	// File format: PNG by default, or SVG (vector image).
    );

    // In-memory overloads: identical drawing, but the image is returned in imageBytes instead of being written to disk (used by the web viewer).
    // The format defaults to PNG; pass KaryogramFormat::SVG for a vector image that stays sharp when zoomed in.
    bool generateSDDkaryogram(
        const std::vector<double>& chromosomeSizes,
	const std::vector<double>& cellCyclePhase,
	const std::vector<double>& doseOrFluence,
	const std::vector<int>& incidentParticles,
	const std::vector<Exposure>& exposures,
	bool humanGenome,
        std::vector<unsigned char>& imageBytes,		// Receives the encoded PNG or SVG image.
        KaryogramFormat format = KaryogramFormat::PNG
    );

    bool generateSDRkaryogram(
	const SDRmasterHeader& masterHeader,
	const SDRsubHeader& subHeader,
	bool humanGenome,
	std::vector<unsigned char>& imageBytes,		// Receives the encoded PNG or SVG image.
	KaryogramFormat format = KaryogramFormat::PNG
    );

    // Overloads drawing with any annotation instead of -k --hs1/-k -m: e.g. one read by loadUserGenomeAnnotation() (-k -u), humanGenomeAnnotation() (-k --hs1)
    // or an empty GenomeAnnotation() (-k -m). Same drawing as above.
    bool generateSDDkaryogram(const std::vector<double>& chromosomeSizes, const std::vector<double>& cellCyclePhase, const std::vector<double>& doseOrFluence,
        const std::vector<int>& incidentParticles, const std::vector<Exposure>& exposures, const GenomeAnnotation& annotation,
        const std::string& outputFilename, KaryogramFormat format = KaryogramFormat::PNG);
    bool generateSDDkaryogram(const std::vector<double>& chromosomeSizes, const std::vector<double>& cellCyclePhase, const std::vector<double>& doseOrFluence,
        const std::vector<int>& incidentParticles, const std::vector<Exposure>& exposures, const GenomeAnnotation& annotation,
        std::vector<unsigned char>& imageBytes, KaryogramFormat format = KaryogramFormat::PNG);
    bool generateSDRkaryogram(const SDRmasterHeader& masterHeader, const SDRsubHeader& subHeader, const GenomeAnnotation& annotation,
        const std::string& outputFilename, KaryogramFormat format = KaryogramFormat::PNG);
    bool generateSDRkaryogram(const SDRmasterHeader& masterHeader, const SDRsubHeader& subHeader, const GenomeAnnotation& annotation,
        std::vector<unsigned char>& imageBytes, KaryogramFormat format = KaryogramFormat::PNG);

    // Prints warnings, once per input file, about how an annotation (a built-in human build or a user file) fits the file's chromosomes
    // (chromosomeSizes: count, then sizes in Mbp): chromosomes the annotation has no centromere (or, with cytobands, no cytobands) for, sizes that
    // differ from the cytoband chromosome lengths by more than 1%, and centromere-file centromeres that end past the file's chromosome.
    // annotationSource names the annotation in the messages, e.g. "cytoband file" or "GRCh38 (hg38) genome build". Changes nothing.
    void warnAboutAnnotation(const GenomeAnnotation& annotation, const std::vector<double>& chromosomeSizes,
        const std::string& annotationSource = "");


    // Chromosome label positions from the most recent generateSDRkaryogram() call (empty after an SDD karyogram).
    // Used by the CLI to make the labels clickable in the web viewer.
    const std::vector<KaryogramLabelRegion>& getLabelRegions() const { return labelRegions; }

    // Every homolog slot of the most recent generateSDRkaryogram() or generateSDDkaryogram() call, with each drawn piece (SDR) or chromatid with
    // its SSB and DSB sites (SDD) at its true size.
    // Used by the web viewer to open a zoomed view of a homolog when it is clicked.
    const std::vector<KaryogramDetailSlot>& getDetailSlots() const { return detailSlots; }


private:

    std::vector<KaryogramLabelRegion> labelRegions;	// Filled while drawing an SDR karyogram, see getLabelRegions().

    // Zoomed homolog view (see getDetailSlots()). Pieces are recorded only while a slot is open, so off-screen measuring passes and the legend are left out.
    std::vector<KaryogramDetailSlot> detailSlots;
    int currentDetailSlot = -1;				// Index into detailSlots of the slot being drawn, -1 when nothing is recorded
    int detailHomeStrandID = -1;				// Home strand of the slot being drawn
    double detailMbpPerPixel = 0.0;				// Karyogram scale, for bars whose segments carry no positions
    std::vector<SDRindelEvent> detailIndels;		// Indels of the cell being drawn: never drawn on the karyogram, marked in the zoomed view
    const SDRmasterHeader* detailMasterHeader = nullptr;	// Header of the cell being drawn, for chromosome sizes
    const GenomeAnnotation* activeAnnotation = nullptr;	// Centromeres and cytobands of the karyogram being drawn, set at the start of each render
    std::set<int> emptySlotStrandIDs;			// SDR original strands whose slot is drawn empty (all of their material sits in other slots), see KaryogramLabelRegion
    std::map<int, std::string> detailStrandNames;		// Original strand ID -> its homolog's name, e.g. "Chromosome 5, homolog 2"

    // Starts recording a homolog slot's pieces under the given title; returns its index. endDetailSlot() stops recording and drops an empty slot.
    int beginDetailSlot(const std::string& title, int homeOldStrandID);
    void endDetailSlot();
    // Records a bar drawn by drawPaintedFragment() at its true size: maps the drawn (minimum-height-adjusted) pixel positions of its chevrons and
    // arrows back to Mbp along the piece and adds markers for the cell's indels that fall on it.
    void recordDetailBar(double x, double y, double height, double width, const std::vector<PaintedSegment>& trueSegments, const std::vector<PaintedSegment>& drawnSegments,
                         const std::vector<std::pair<double, double>>& chevronsPx, const std::vector<std::pair<double, double>>& arrowsPx,
                         const std::vector<bool>& dashedBoundary, const std::vector<bool>& hiddenBoundary, bool roundTopCap, bool roundBottomCap, bool drawOutline);
    // Records a circular piece (ecDNA or ring) clickable over the circle drawn at (centerX, centerY).
    void recordDetailCircle(const SDRdataRecord& record, double centerX, double centerY, double diameter);

    // Draws a chromosome label at the current point and records its bounding box and original strands in labelRegions.
    void drawChromosomeLabel(cairo_t* cr, const std::string& label, double x, double y, const std::vector<int>& oldStrandIDs);

    // Shared drawing code behind both overloads. Writes to outputFilename when imageBytes is null, otherwise encodes the image into imageBytes, in the given format.
    bool renderSDDkaryogram(const std::vector<double>& chromosomeSizes, const std::vector<double>& cellCyclePhase, const std::vector<double>& doseOrFluence, const std::vector<int>& incidentParticles, const std::vector<Exposure>& exposures, const GenomeAnnotation& annotation, const std::string& outputFilename, std::vector<unsigned char>* imageBytes, KaryogramFormat format);
    bool renderSDRkaryogram(const SDRmasterHeader& masterHeader, const SDRsubHeader& subHeader, const GenomeAnnotation& annotation, const std::string& outputFilename, std::vector<unsigned char>* imageBytes, KaryogramFormat format);
    // Creates the drawing surface: an image (pixel) surface for PNG, or an SVG surface that writes vector output to outputFilename or streams it into imageBytes.
    cairo_surface_t* createKaryogramSurface(int width, int height, const std::string& outputFilename, std::vector<unsigned char>* imageBytes, KaryogramFormat format);
    // Finishes the image: encodes the PNG to the file or buffer, or completes the SVG document.
    bool writeKaryogramImage(cairo_surface_t* surface, const std::string& outputFilename, std::vector<unsigned char>* imageBytes, KaryogramFormat format);
    // Overload for a karyogram drawn on a recording surface (everything except the legend): places the legend a fixed gap below the lowest
    // thing drawn (the labels of the lowest chromosome row), sizes the image to fit, then writes it as above. Takes ownership of `content`.
    bool writeKaryogramImage(cairo_surface_t* content, int width, void (Karyogram::*drawLegend)(cairo_t*, double), const std::string& outputFilename, std::vector<unsigned char>* imageBytes, KaryogramFormat format);

    // Function to generate chromosome colors depending on the number of chromosomes, and to choose colors that are different enough between successive chromosomes.
    RGB generateChromosomeColor(int chromosomeNumber, int totalChromosomes);
    // For SDR tracking of chromosome colors during rearrangements
    RGB getColorForOriginalStrand(int oldStrandID, const SDRmasterHeader& masterHeader);
    bool isSecondHomologStrand(int oldStrandID, const SDRmasterHeader& masterHeader);

    // Helper functions to build the mutated segments onto the original chromosome strands, adjusting the color depending on the origin of the mutation, or white for deletions
    std::vector<PaintedSegment> buildPaintedSegments(const SDRdataRecord& record, const SDRmasterHeader& masterHeader);
    std::vector<PaintedSegment> buildDeletionRemainingSegments(const SDRdataRecord& record, int homeOldStrandID, const SDRmasterHeader& masterHeader);
    // movedPiecesLayout: single-strand record with pieces moved within the chromosome, see buildDeletionRemainingSegments
    std::vector<PaintedSegment> buildMixedStrandSegmentsWithGaps(const SDRdataRecord& record, int homeOldStrandID, const SDRmasterHeader& masterHeader, double& outTotalLengthMbp, bool movedPiecesLayout = false);

    // The main draw chromosome function, accounting for individual chromosome sizes and centromere ranges and locations.
    void drawChromosome(cairo_t* cr, double x, double y, double height, double width, RGB color, double centromereStart, double centromereEnd, bool dashedOutline = false);
    // Post-replication (SDD): two sister chromatids side by side that share one centromere, pinched sharply on their outer sides (X shape), like a real replicated chromosome.
    // x is the left edge of the first chromatid; the second starts at x + width + chromatidGap.
    void drawReplicatedChromosome(cairo_t* cr, double x, double y, double height, double width, double chromatidGap, RGB color, double centromereStart, double centromereEnd, bool dashedOutline = false);
    // The main draw mutated chromosome function, accounting additionally for foreign segments with different colors, inversion markers, white deletion segments.
    void drawPaintedFragment(cairo_t* cr, double x, double y, double height, double width, const std::vector<PaintedSegment>& segments, bool roundTopCap = true, bool roundBottomCap = true, bool drawOutline = true);
    std::vector<PaintedSegment> applyMinimumSegmentHeight(const std::vector<PaintedSegment>& segments, double height, double minPixels);	// Keeps tiny segments at least minPixels tall
    // Function to help stack mutated segments onto original intact chromosomes with their original colors, determines positioning of the mutated segments and deleted segments
    void drawStackedMutations(cairo_t* cr, const std::vector<const SDRdataRecord*>& records, double slotCenterX, double posY, double chromosomeWidth, double maxLengthMbp, double maxRenderHeight, const SDRmasterHeader& masterHeader, int homeOldStrandID);

    // Use to obtain the stored single- and double-strand break locations in each exposure and determine their coordinates on the Karyogram.
    std::vector<DamageLocation> getDoubleStrandBreaks(const std::vector<Exposure>& exposures);
    std::vector<DamageLocation> getSingleStrandBreaks(const std::vector<Exposure>& exposures);

    // Convert damage locations in base pairs to a fractional length along the chromosome for easy Karyogram pixel conversion.
    double getDamageFraction(const DamageLocation& damage, double chromosomeSize);

    // Functions to draw the damage locations at a given x and y coordinate on the Karyogram, the entire width of the drawn chromosome.
    void drawDoubleStrandBreakMarker(cairo_t* cr, double x, double y, double chromosomeWidth);
    void drawSingleStrandBreakMarker(cairo_t* cr, double x, double y, double markerLength);
    // Draw symbol for inverted segments arising from mutations in the SDR file
    void drawInversionChevron(cairo_t* cr, double centerX, double topY, double bottomY, double width);
    // Draw the red hooked arrow of an intra-chromosomal move, left of a chromosome edge: from fromY (where the piece was cut out) to toY (middle of the moved piece).
    void drawMovedSegmentArrow(cairo_t* cr, double edgeX, double fromY, double toY, double bulge, double lineWidth, double headLength, double headHalfWidth);
    // Draw symbol for ecDNA mutated segments found in SDR file.
    void drawCircularFragment(cairo_t* cr, double centerX, double centerY, double diameter, RGB color);
    // Draw ecDNA mutated segment combined from multiple foreign strands in SDR file
    void drawPieChartFragment(cairo_t* cr, double centerX, double centerY, double diameter, const std::vector<std::pair<RGB, double>>& wedges);
    void drawRingFragment(cairo_t* cr, double centerX, double centerY, double outerDiameter, RGB color, double centromereStartFraction, double centromereEndFraction, bool dashedOutline = false);
    // Draw a circular piece of a single chromosome: a ring (with centromere) if any of its fragments carries a centromere, otherwise ecDNA.
    void drawSingleOriginCircularPiece(cairo_t* cr, const SDRdataRecord& record, double centerX, double centerY, double diameter, int homeOldStrandID, const SDRmasterHeader& masterHeader);
    // Draw the inner circle on ecDNA fragments to resemble a ring fragment.
    void drawCircularFragmentInnerRing(cairo_t* cr, double centerX, double centerY, double outerDiameter);

    // Returns a chromosome's corresponding centromere start and end locations to draw the centromere ellipse on the karyogram.
    // Name of the chromosome an original strand (SDR) or chromosome size entry (SDD) belongs to, e.g. "5", "X" or "Y", from the order of the file's
    // chromosome sizes (non-homologous, adjacent or split homologs; Y and X always last). Both homologs of chromosome 5 return "5".
    std::string chromosomeNameForStrand(int strandID, const std::vector<double>& chromosomeSizes);
    // True when the last two chromosome sizes (normally Y then X) differ by at most sexChromosomeToleranceMbp: the genome is then XX, both
    // strands are drawn as the two homologs of X in one slot and no Y slot is drawn.
    static bool hasTwoXChromosomes(const std::vector<double>& chromosomeSizes);
    static constexpr double sexChromosomeToleranceMbp = 0.1;
    bool getCentromereForOriginalStrand(int oldStrandID, const SDRmasterHeader& masterHeader, double&centromereStartBP, double& centromereEndBP);			// Check if original strand has centromere in the given range

    // Helper functions to modify the chromosome heights and widths to adjust for mutated content being carried over into this slot.
    double computeSDRbarHeight(double lengthMbp, double maxLengthMbp, double maxRenderHeight);
    double computeMaxBarHeight(const std::vector<const SDRdataRecord*>& records, double maxLengthMbp, double maxRenderHeight, int homeOldStrandID, const SDRmasterHeader& masterHeader);
    double computeSlotWidth(const std::vector<const SDRdataRecord*>& records, int homeOldStrandID, double chromosomeWidth, double maxLengthMbp, double maxRenderHeight, const SDRmasterHeader& masterHeader, double& outColumn2Width);
    int computeExcisedColumnLayout(const std::vector<const SDRdataRecord*>& excisedRecords, double maxLengthMbp, double maxRenderHeight, double maxColumnHeight, double verticalGap, std::vector<double>& outHeights);

    // Function to draw the SDD karyogram legend at the bottom.
    void drawSDDlegend(cairo_t* cr, double legendY);
    // Function to draw the karyogram summary box at the top.
    void drawSDDsummary(cairo_t* cr, const std::vector<double>& cellCyclePhase, const std::vector<Exposure>& exposures, const std::vector<double>& doseOrFluence, const std::vector<int>& incidentParticles);
    // Function to draw the top SDR karyogram summary box summarizing which mutations were in the SDR file
    void drawSDRsummary(cairo_t* cr, const SDRmasterHeader& masterHeader, const SDRsubHeader& subHeader);
    // Draw legend at bottom of the SDR karyogram which has different symbols than the SDD file karyogram
    void drawSDRlegend(cairo_t* cr, double legendY);

    // Function that will determine how the user passed the sizes of the chromosomes (non-homologous, adjacent-homologous, or split-homologous order).
    ChromosomeLayout determineChromosomeLayout(const std::vector<double>& chromosomeSizes);

    // Function to check if the SDR data entries are depciting mutations, or are the original intact strand information
    std::vector<const SDRdataRecord*> filterBaselineIfMutated(const std::vector<const SDRdataRecord*>& records, int numOriginalStrands);

    // Functions to alter the drawing of certain mutations depending on the specific mutation involved
    bool isDeletionShape(const std::vector<const SDRdataRecord*>& records, int homeOldStrandID, const SDRmasterHeader& masterHeader);				// For long deletions
    bool isECDNAshape(const std::vector<const SDRdataRecord*>& records, int homeOldStrandID, const SDRmasterHeader& masterHeader);				// For ecDNA mutations
    bool isDeletionInversionShape(const std::vector<const SDRdataRecord*>& records, int homeOldStrandID);							// For deletion-inversion mutations
    bool isDeletionTranslocationDonorShape(const std::vector<const SDRdataRecord*>& records, int homeOldStrandID);						// For deletion-translocation mutations
    bool analyzeHomeStrandGapShape(const std::vector<const SDRdataRecord*>& records, int homeOldStrandID, const SDRmasterHeader& masterHeader, const SDRdataRecord*& remainingRecord, std::vector<const SDRdataRecord*>& pieceRecords);	// Unified gap shape: deletions (with or without excised), del-inversions, ecDNA, lone gaps
    bool isChromosomeRingShape(const std::vector<const SDRdataRecord*>& records, int homeOldStrandID, const SDRmasterHeader& masterHeader);
    bool isLoneGapShape(const std::vector<const SDRdataRecord*>& records, int homeOldStrandID);									// For deletion-insertion mutations

    // Helper functions to stack mutated chromosome segments of different colors on top of the original segments and remove the correct amount of 
    // chromosome if a deletion occurs.
    SDRdataRecord concatenateRecordsForDrawing(const std::vector<const SDRdataRecord*>& records, int homeOldStrandID);
    std::vector<const SDRdataRecord*> clusterRecordsForDrawing(const std::vector<const SDRdataRecord*>& records, int homeOldStrandID, std::vector<SDRdataRecord>& mergedStorage, const SDRmasterHeader& masterHeader);

    // If intact chromosome strands are not listed in SDR data record, synthesize them using the intact chromosome sizes.
    std::vector<const SDRdataRecord*> synthesizeIntactRecordIfMissing(int oldStrandID, int cellID, const SDRmasterHeader& masterHeader, std::vector<SDRdataRecord>& intactRecordStorage);

};

} //namespace radikaryo


#endif
