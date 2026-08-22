/**
 * Patient Service & Aggregator Layer for VariantInsight
 * 
 * Provides communication with FastAPI backend endpoints (/api/auth/login, /api/patient/:id,
 * /api/triage, /api/compare) with dynamic offline client-side aggregation fallback.
 */

const API_BASE = "http://localhost:8000/api";

// Curated offline gene knowledge for client-side resilience
export const GENE_KNOWLEDGE = {
  BRCA1: {
    function: "BRCA1 produces a vital tumor suppressor protein that repairs broken DNA strands and maintains genetic stability in cells.",
    concern: "Changes in BRCA1 can reduce cellular DNA repair efficiency, associated with hereditary breast and ovarian cancer risks when pathogenic."
  },
  BRCA2: {
    function: "BRCA2 produces a key protein involved in repairing damaged DNA and homologous recombination, ensuring safe cell division.",
    concern: "Alterations in BRCA2 may impair natural DNA repair mechanisms, evaluated for hereditary risks in breast, ovarian, prostate, and pancreatic conditions."
  },
  LDLR: {
    function: "LDLR provides instructions for building low-density lipoprotein receptors that clear 'bad' LDL cholesterol from the bloodstream.",
    concern: "Variations in LDLR can influence blood cholesterol clearance, relevant to cardiovascular wellness and familial hypercholesterolemia."
  },
  MYH7: {
    function: "MYH7 encodes the beta-myosin heavy chain protein in heart muscle fibers that generates the mechanical pumping force for the heartbeat.",
    concern: "Variations in MYH7 can influence heart muscle contraction and elasticity, commonly evaluated in hypertrophic and dilated cardiomyopathies."
  },
  CFTR: {
    function: "CFTR produces a chloride channel that balances the flow of salt and fluids across cells in the lungs, digestive tract, and sweat glands.",
    concern: "Disruptions in CFTR can lead to thicker-than-normal mucus secretions, the primary characteristic of cystic fibrosis."
  },
  TP53: {
    function: "TP53 is the 'guardian of the genome,' producing the p53 protein that regulates cell division and prevents damaged cells from dividing.",
    concern: "Variations in TP53 may reduce cellular response to DNA damage, associated with hereditary tumor predisposition when pathogenic."
  },
  KRAS: {
    function: "KRAS functions as an essential molecular switch in cellular signaling pathways that govern cell growth and division.",
    concern: "Variations in KRAS can cause persistent signaling for cellular growth, commonly assessed in precision oncology."
  },
  HBB: {
    function: "HBB provides instructions for making the beta-globin subunit of hemoglobin, which carries oxygen in red blood cells throughout the body.",
    concern: "Variations in HBB can alter red blood cell stability or shape, relevant to sickle cell disease and beta-thalassemias."
  },
  MSH2: {
    function: "MSH2 is a DNA mismatch repair protein that corrects errors occurring during DNA copying before cells divide.",
    concern: "Variations in MSH2 may reduce mismatch repair efficiency, evaluated in hereditary colorectal conditions such as Lynch syndrome."
  },
  F5: {
    function: "F5 makes coagulation factor V, an essential blood clotting protein that helps prevent excessive bleeding after injury.",
    concern: "Common variations like Factor V Leiden slightly alter the inactivation of factor V, influencing normal blood clotting balance."
  }
};

export function getGeneInfo(gene) {
  const clean = (gene || "").toUpperCase();
  if (GENE_KNOWLEDGE[clean]) {
    return GENE_KNOWLEDGE[clean];
  }
  return {
    function: `The ${gene || "specified"} gene plays an important biological role in cellular physiology and protein synthesis.`,
    concern: `Variations in ${gene || "this gene"} are evaluated by genetics professionals in the context of personal and family health history.`
  };
}

/**
 * Dynamic client-side aggregator to transform raw variant records into patient model
 */
export function aggregateRawVariants(rawVariants, patientId = "PT1024", patientName = "Eleanor Vance") {
  const totalVariants = rawVariants.length;
  let pathogenic = 0;
  let benign = 0;
  let vus = 0;
  let highPriority = 0;
  let mediumPriority = 0;
  let lowPriority = 0;

  const findings = [];

  rawVariants.forEach((v, idx) => {
    const status = v.triage_status || "VUS";
    const score = parseFloat(v.priority_score || 0.0);
    const gene = v.gene || "Unknown";
    const coord = v.variant_coord || `${v.chromosome}:${v.position} ${v.ref}>${v.alt}`;
    const consequence = v.consequence || "variant";
    const impact = v.impact || "MODERATE";
    const aaChange = v.amino_acid_change || "";
    const gnomadAf = v.gnomad_af || "0.000000";
    const disease = v.clinvar_disease || "";

    const statusLower = status.toLowerCase();
    if (statusLower.includes("pathogenic")) {
      pathogenic++;
    } else if (statusLower.includes("benign")) {
      benign++;
    } else {
      vus++;
    }

    let priorityTier = "LOW";
    if (statusLower.includes("pathogenic") || statusLower.includes("benign")) {
      priorityTier = "RESOLVED";
    } else if (score >= 8.0) {
      priorityTier = "HIGH";
      highPriority++;
    } else if (score >= 4.0) {
      priorityTier = "MEDIUM";
      mediumPriority++;
    } else if (score > 0) {
      priorityTier = "LOW";
      lowPriority++;
    }

    if (score > 0 || statusLower.includes("pathogenic") || statusLower.includes("vus")) {
      const geneInfo = getGeneInfo(gene);

      // Translate evidence into patient-friendly reasons
      const whyPrioritized = [];
      const afNum = parseFloat(gnomadAf);
      if (isNaN(afNum) || afNum === 0 || afNum < 0.001) {
        whyPrioritized.push("This genetic variation is uncommon or rarely observed in general population databases.");
      } else {
        whyPrioritized.push(`This variation has a recorded population frequency of ${(afNum * 100).toFixed(3)}%.`);
      }

      if (impact.toUpperCase() === "HIGH") {
        whyPrioritized.push("The variation occurs in a critical region that is predicted to significantly alter how the protein is formed.");
      } else if (impact.toUpperCase() === "MODERATE") {
        whyPrioritized.push("The variation changes a single amino acid building block, which may alter the protein's structure or function.");
      } else {
        whyPrioritized.push("The variation is located within an active functional region of the gene.");
      }

      if (status.includes("Conflicting")) {
        whyPrioritized.push("Different certified medical laboratories currently have differing interpretations in scientific databases.");
      } else if (status.includes("Pathogenic")) {
        whyPrioritized.push("Medical consensus databases have confirmed this specific variation in clinical literature.");
      } else {
        whyPrioritized.push("There is currently limited published medical evidence about this specific variation, classifying it as an unresolved finding.");
      }
      whyPrioritized.push("The gene is recognized for having an important biological role in normal physiological function.");

      // Recommendations
      let recommendations = [];
      if (statusLower.includes("pathogenic")) {
        recommendations = [
          "Share and discuss this report with your prescribing physician or medical specialist.",
          "Consider a consultation with a certified genetic counselor to review family history.",
          "Discuss whether guideline-directed screening, surveillance, or preventative strategies are appropriate for you.",
          "Family members may benefit from learning about this finding if inherited testing is recommended."
        ];
      } else if (priorityTier === "HIGH") {
        recommendations = [
          "Discuss this result with your healthcare provider or a medical genetics specialist.",
          "Your doctor can determine whether personal medical history or family history provides clearer context.",
          "Periodic re-evaluation is recommended, as new scientific evidence is regularly published for rare variations.",
          "No immediate change to your current medical treatments is recommended solely based on an uncertain finding."
        ];
      } else if (priorityTier === "MEDIUM") {
        recommendations = [
          "Review this finding with your doctor during your next scheduled medical consultation.",
          "Your healthcare provider will keep this report on record for future reference.",
          "As genomic knowledge expands, your clinical team may check for updated scientific classifications.",
          "Remember that uncertain findings are extremely common on modern DNA tests and are not a disease diagnosis."
        ];
      } else {
        recommendations = [
          "This finding has lower clinical priority and does not require urgent medical evaluation.",
          "Routine healthcare follow-up with your primary physician is appropriate.",
          "Your clinical team may review your genetic test results periodically as part of routine health maintenance."
        ];
      }

      // Safe health concern description
      let possibleHealthConcern = "";
      if (disease && !["none", "not provided", ""].includes(disease.toLowerCase())) {
        possibleHealthConcern = `This variation occurs in the ${gene} gene, which in medical research is studied in relation to ${disease}. However, because this is an uncertain finding, having this variation does NOT mean you currently have or will definitely develop this condition.`;
      } else {
        possibleHealthConcern = `${geneInfo.concern} Genetic results should always be interpreted in combination with personal medical and family history.`;
      }

      // What this means
      let whatThisMeans = "";
      if (statusLower.includes("pathogenic")) {
        whatThisMeans = `This variation in ${gene} has been confirmed in medical databases to be medically significant. It alters normal genetic instructions in a known manner, providing actionable information for your healthcare team.`;
      } else if (status.includes("Conflicting")) {
        whatThisMeans = `This is classified as an uncertain variant with conflicting scientific interpretations. Some medical research groups consider variations in ${gene} significant, while others consider them uncertain. Your doctor will weigh this finding in the context of your overall health.`;
      } else {
        whatThisMeans = `This is classified as a Variant of Uncertain Significance (VUS) in the ${gene} gene. Everyone's DNA contains natural spelling differences. At present, scientific databases do not yet have enough information to confirm whether this specific variation is completely harmless or if it influences gene function.`;
      }

      findings.push({
        finding_id: `FINDING-${String(idx + 1).padStart(3, "0")}`,
        gene,
        variant: coord,
        chromosome: v.chromosome || "",
        position: v.position || 0,
        ref: v.ref || "",
        alt: v.alt || "",
        consequence,
        impact,
        amino_acid_change: aaChange,
        gnomad_af: gnomadAf,
        clinvar_status: v.clinvar_status || "None",
        clinvar_disease: disease,
        classification: status,
        priority: priorityTier,
        priority_score: score,
        patient_summary: v.patient_summary || "",
        clinician_summary: v.clinician_summary || "",
        what_was_found: `A genetic spelling change was identified in ${gene} (${coord}) with predicted consequence '${consequence.replace(/_/g, " ")}'.`,
        gene_function: geneInfo.function,
        what_this_means: whatThisMeans,
        possible_health_concern: possibleHealthConcern,
        why_prioritized: whyPrioritized,
        recommended_next_steps: recommendations
      });
    }
  });

  findings.sort((a, b) => b.priority_score - a.priority_score);

  const highCnt = findings.filter(f => f.priority === "HIGH").length;
  const overallSummary = findings.length === 0
    ? "Your genomic analysis did not identify any high-priority variants or significant actionable alterations. All analysed variations represent common benign polymorphisms or standard human genetic variations."
    : `Your genomic analysis evaluated ${totalVariants.toLocaleString()} genetic loci and identified ${findings.length} finding${findings.length > 1 ? "s" : ""} requiring clinical context. Of these, ${highCnt} finding${highCnt !== 1 ? "s are" : " is"} prioritized for discussion with your healthcare provider. Uncertain genetic findings (VUS) are very common on modern sequencing panels and represent variations where medical science is actively accumulating evidence.`;

  return {
    patient_id: patientId,
    patient_name: patientName,
    analysis_date: "2026-08-22",
    analysis_status: "Complete",
    summary: {
      total_variants: totalVariants,
      pathogenic,
      benign,
      vus,
      high_priority: highPriority,
      medium_priority: mediumPriority,
      low_priority: lowPriority,
      flagged_count: findings.length
    },
    findings,
    overall_summary: overallSummary,
    recommended_actions: [
      "Schedule a follow-up appointment with your doctor or clinical geneticist to discuss these findings.",
      "Do NOT make changes to your medical medications or treatments based solely on uncertain genetic findings.",
      "Keep a copy of this consolidated genomic report in your personal medical records for future reference.",
      "Your clinical team may periodically re-check clinical databases as scientific knowledge advances."
    ],
    disclaimer: "This report is generated for informational and educational purposes to facilitate informed discussions between patients and qualified healthcare providers. Genetic variations should always be evaluated in conjunction with personal and family medical history. This document does not constitute a definitive medical diagnosis."
  };
}

/**
 * Compare two patient-level reports
 */
export function compareReportsLocally(origReport, addReport) {
  const makeKey = (f) => {
    const chrom = String(f.chromosome || "").toLowerCase().replace("chr", "");
    const pos = String(f.position || "");
    const ref = String(f.ref || "").toUpperCase();
    const alt = String(f.alt || "").toUpperCase();
    return `${chrom}_${pos}_${ref}_${alt}`;
  };

  const origMap = {};
  (origReport.findings || []).forEach(f => { origMap[makeKey(f)] = f; });

  const addMap = {};
  (addReport.findings || []).forEach(f => { addMap[makeKey(f)] = f; });

  const allKeys = Array.from(new Set([...Object.keys(origMap), ...Object.keys(addMap)])).sort();
  const comparisons = [];
  let matchCount = 0;
  let diffCount = 0;
  let newCount = 0;

  allKeys.forEach(key => {
    const origF = origMap[key];
    const addF = addMap[key];

    if (origF && addF) {
      const statusMatch = origF.classification === addF.classification;
      const priorityMatch = origF.priority === addF.priority;

      let compType = "MATCH";
      let notes = "Consistent classification and priority score across both analyses.";
      if (statusMatch && priorityMatch) {
        matchCount++;
      } else if (!statusMatch) {
        compType = "CLASSIFICATION DIFFERENCE";
        notes = `Original: ${origF.classification} vs New: ${addF.classification}`;
        diffCount++;
      } else {
        compType = "PRIORITY DIFFERENCE";
        notes = `Original Priority: ${origF.priority} (${origF.priority_score}) vs New: ${addF.priority} (${addF.priority_score})`;
        diffCount++;
      }

      comparisons.push({
        variant_key: key,
        gene: origF.gene || addF.gene,
        variant: origF.variant || addF.variant,
        comparison_type: compType,
        original_status: origF.classification,
        original_priority: origF.priority,
        original_score: origF.priority_score,
        new_status: addF.classification,
        new_priority: addF.priority,
        new_score: addF.priority_score,
        notes
      });
    } else if (addF && !origF) {
      newCount++;
      comparisons.push({
        variant_key: key,
        gene: addF.gene,
        variant: addF.variant,
        comparison_type: "NEW FINDING",
        original_status: "Not Analyzed",
        original_priority: "N/A",
        original_score: 0.0,
        new_status: addF.classification,
        new_priority: addF.priority,
        new_score: addF.priority_score,
        notes: "Novel finding identified in the additional uploaded VCF."
      });
    } else if (origF && !addF) {
      comparisons.push({
        variant_key: key,
        gene: origF.gene,
        variant: origF.variant,
        comparison_type: "NOT PRESENT",
        original_status: origF.classification,
        original_priority: origF.priority,
        original_score: origF.priority_score,
        new_status: "Not Included",
        new_priority: "N/A",
        new_score: 0.0,
        notes: "Variant was present in baseline patient data but not in uploaded file."
      });
    }
  });

  return {
    total_compared: allKeys.length,
    matches: matchCount,
    differences: diffCount,
    new_findings: newCount,
    summary_insight: `Compared ${allKeys.length} unique loci across both analyses: ${matchCount} exact matches, ${diffCount} priority/classification difference(s), and ${newCount} new finding(s). Differences may occur due to variations in gene annotation sources or targeted panel filtering.`,
    comparisons
  };
}

/**
 * Service API Methods
 */
export async function loginPatient(patientId, password) {
  try {
    const res = await fetch(`${API_BASE}/auth/login`, {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ patient_id: patientId, password })
    });
    if (res.ok) {
      return await res.json();
    }
  } catch (err) {
    console.warn("Backend login offline, attempting demo fallback:", err);
  }

  // Fallback demo authentication
  const pid = (patientId || "").trim().toUpperCase();
  const pwd = (password || "").trim();
  if ((pid === "PT1024" && pwd === "demo123") || (pwd === "demo123" && pid)) {
    return {
      success: true,
      patient_id: pid,
      patient_name: pid === "PT1024" ? "Eleanor Vance" : `Patient ${pid}`,
      token: `demo-session-${pid}`,
      message: "Authentication successful (Local Demo Mode)"
    };
  }

  throw new Error("Invalid Patient ID or Password. Please use Demo credentials: Patient ID 'PT1024', Password 'demo123'.");
}

export async function fetchPatientData(patientId) {
  try {
    const res = await fetch(`${API_BASE}/patient/${patientId}`);
    if (res.ok) {
      return await res.json();
    }
  } catch (err) {
    console.warn("Backend /api/patient offline, falling back to local dataset:", err);
  }

  // Fetch or import local results.json dynamically
  try {
    const localRes = await fetch("/results.json");
    if (localRes.ok) {
      const raw = await localRes.json();
      return aggregateRawVariants(raw, patientId, "Eleanor Vance");
    }
  } catch (e) {
    console.warn("Could not fetch /results.json:", e);
  }

  // Hard fallback to built-in sample data
  const fallbackSample = [
    { chromosome: "chr13", position: 32315474, ref: "G", alt: "A", variant_coord: "chr13:32,315,474 G>A", gene: "BRCA2", consequence: "stop_gained", impact: "HIGH", amino_acid_change: "p.Ala938Ter", gnomad_af: "0.000000", clinvar_status: "None", triage_status: "VUS", priority_score: 10.0 },
    { chromosome: "chr19", position: 11105436, ref: "G", alt: "A", variant_coord: "chr19:11,105,436 G>A", gene: "LDLR", consequence: "stop_gained", impact: "HIGH", amino_acid_change: "p.Trp140Ter", gnomad_af: "0.000000", clinvar_status: "None", triage_status: "VUS", priority_score: 10.0 },
    { chromosome: "chr17", position: 43045705, ref: "G", alt: "A", variant_coord: "chr17:43,045,705 G>A", gene: "BRCA1", consequence: "missense_variant", impact: "MODERATE", amino_acid_change: "p.Cys61Gly", gnomad_af: "0.000012", clinvar_status: "Conflicting interpretations of pathogenicity", clinvar_disease: "Hereditary breast and ovarian cancer", triage_status: "VUS (Conflicting)", priority_score: 8.5 },
    { chromosome: "chr7", position: 117559590, ref: "C", alt: "T", variant_coord: "chr7:117,559,590 C>T", gene: "CFTR", consequence: "missense_variant", impact: "MODERATE", amino_acid_change: "p.Phe508del", gnomad_af: "0.000000", clinvar_status: "Conflicting interpretations of pathogenicity", clinvar_disease: "Cystic fibrosis", triage_status: "VUS (Conflicting)", priority_score: 8.0 },
    { chromosome: "chr14", position: 23425000, ref: "C", alt: "T", variant_coord: "chr14:23,425,000 C>T", gene: "MYH7", consequence: "missense_variant", impact: "MODERATE", amino_acid_change: "p.Arg719Trp", gnomad_af: "0.000000", clinvar_status: "None", triage_status: "VUS", priority_score: 7.0 },
    { chromosome: "chr1", position: 169519049, ref: "C", alt: "T", variant_coord: "chr1:169,519,049 C>T", gene: "F5", consequence: "missense_variant", impact: "MODERATE", amino_acid_change: "p.Arg506Gln", gnomad_af: "0.000000", clinvar_status: "Benign/Likely benign", clinvar_disease: "Thrombophilia", triage_status: "Benign", priority_score: 0.0 },
    { chromosome: "chr12", position: 25245350, ref: "C", alt: "T", variant_coord: "chr12:25,245,350 C>T", gene: "KRAS", consequence: "missense_variant", impact: "MODERATE", amino_acid_change: "p.Gly12Asp", gnomad_af: "0.000000", clinvar_status: "Pathogenic", clinvar_disease: "Cardiofaciocutaneous syndrome", triage_status: "Pathogenic", priority_score: 0.0 },
    { chromosome: "chr11", position: 5227002, ref: "T", alt: "A", variant_coord: "chr11:5,227,002 T>A", gene: "HBB", consequence: "missense_variant", impact: "MODERATE", amino_acid_change: "p.Glu7Val", gnomad_af: "0.012719", clinvar_status: "Pathogenic", clinvar_disease: "Sickle cell disease", triage_status: "Pathogenic", priority_score: 0.0 },
    { chromosome: "chr2", position: 47702200, ref: "G", alt: "A", variant_coord: "chr2:47,702,200 G>A", gene: "MSH2", consequence: "synonymous_variant", impact: "LOW", amino_acid_change: "p.Leu170Leu", gnomad_af: "0.000000", clinvar_status: "None", triage_status: "Benign", priority_score: 0.0 }
  ];
  return aggregateRawVariants(fallbackSample, patientId, "Eleanor Vance");
}

export async function uploadAndTriage(file) {
  const formData = new FormData();
  formData.append("file", file);

  const res = await fetch(`${API_BASE}/triage`, {
    method: "POST",
    body: formData
  });

  if (!res.ok) {
    const errorData = await res.json().catch(() => ({}));
    throw new Error(errorData.detail || `Upload analysis failed (${res.status})`);
  }

  return await res.json();
}

export async function compareAnalysesAPI(originalReport, additionalReport) {
  try {
    const res = await fetch(`${API_BASE}/compare`, {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({
        original_report: originalReport,
        additional_report: additionalReport
      })
    });
    if (res.ok) {
      return await res.json();
    }
  } catch (err) {
    console.warn("Backend /api/compare unavailable, comparing client-side:", err);
  }
  return compareReportsLocally(originalReport, additionalReport);
}
