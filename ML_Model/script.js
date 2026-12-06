const API_BASE_URL = "https://mykshetra.onrender.com";
const API_BASE = "https://mykshetra.onrender.com";
let fieldRecords = [];
let filteredFieldRecords = [];

let currentPage = 1;
const rowsPerPage = 10;

// Request IDs prevent outdated district responses from overwriting newer data.
let districtRequestId = 0;
let villageRequestId = 0;
let fieldRequestId = 0;
let moistureRequestId = 0;
let weatherRequestId = 0;
let waterRequestId = 0;

// --------------------------------------------------
// COMMON HELPERS
// --------------------------------------------------

function escapeHTML(value) {
    return String(value ?? "—").replace(/[&<>"']/g, char => ({
        "&": "&amp;",
        "<": "&lt;",
        ">": "&gt;",
        '"': "&quot;",
        "'": "&#39;"
    })[char]);
    
}

function updateLastUpdated(timestamp) {
    if (!timestamp) return;

    const date = new Date(timestamp);

    if (isNaN(date.getTime())) return;

    const formatted = date.toLocaleString("en-IN", {
        day: "2-digit",
        month: "short",
        year: "numeric",
        hour: "2-digit",
        minute: "2-digit",
        hour12: true,
        timeZone: "Asia/Kolkata"
    });

    document.getElementById("lastUpdatedTime").textContent =
        formatted.replace(",", " ·");
}

function formatNumber(value, decimals = 1) {
    if (value === null || value === undefined || value === "") {
        return "—";
    }

    const number = Number(value);

    return Number.isFinite(number)
        ? number.toFixed(decimals)
        : "—";
}

function formatDate(value) {
    if (!value) return "—";

    const date = new Date(value);

    if (Number.isNaN(date.getTime())) {
        return String(value);
    }

    return date.toLocaleString("en-IN", {
        day: "2-digit",
        month: "short",
        year: "numeric",
        hour: "2-digit",
        minute: "2-digit"
    });
}

function formatProbability(value) {
    if (value === null || value === undefined || value === "") {
        return "—";
    }

    let number = Number(value);

    if (!Number.isFinite(number)) return "—";

    if (number <= 1) number *= 100;

    return `${number.toFixed(2)}%`;
}

function formatRiskChange(current, previous) {

    if (current === null || current === undefined ||
        previous === null || previous === undefined) {
        return "—";
    }

    let currentValue = Number(current);
    let previousValue = Number(previous);

    if (!Number.isFinite(currentValue) ||
        !Number.isFinite(previousValue)) {
        return "—";
    }

    if (currentValue <= 1 && previousValue <= 1) {
        currentValue *= 100;
        previousValue *= 100;
    }

    const change = currentValue - previousValue;

    if (Math.abs(change) < 0.01) {
        return '<span class="risk-unchanged">→ No Change</span>';
    }

    if (change > 0) {
        return '<span class="risk-increased">↑ Increased</span>';
    }

    return '<span class="risk-decreased">↓ Decreased</span>';
}

function getRiskClass(value) {
    const risk = String(value || "").toLowerCase();

    if (risk === "high") return "badge-high";
    if (risk === "medium" || risk === "moderate") return "badge-medium";
    if (risk === "low") return "badge-low";

    return "";
}

// --------------------------------------------------
// DISTRICT SUMMARY
// --------------------------------------------------

function formatCount(value) {
    return Number(value || 0).toLocaleString("en-IN");
}

function updateDistrictSummary(villages) {
    const totals = villages.reduce((sum, village) => {
        sum.fields += Number(village.total_fields || 0);
        sum.high += Number(village.high_risk || 0);
        sum.medium += Number(village.medium_risk || 0);
        sum.low += Number(village.low_risk || 0);

        return sum;
    }, { fields: 0, high: 0, medium: 0, low: 0 });

    const setSummary = (id, value) => {
        const element = document.getElementById(id);
        if (element) element.textContent = formatCount(value);
    };

    setSummary("summaryTotalFields", totals.fields);
    setSummary("summaryHighRisk", totals.high);
    setSummary("summaryMediumRisk", totals.medium);
    setSummary("summaryLowRisk", totals.low);
}

// --------------------------------------------------
// VILLAGE-WISE RISK CHART
// --------------------------------------------------

function renderVillageRisk(villages) {
    const chart = document.getElementById("villageRiskChart");

    if (!Array.isArray(villages) || villages.length === 0) {
        chart.innerHTML =
            '<p class="village-status">No village records were returned for this district.</p>';

        updateDistrictSummary([]);
        return;
    }

    const maxFields = Math.max(
        ...villages.map(v => Number(v.total_fields || 0)),
        1
    );

    const columns = villages.map(village => {
        const total = Number(village.total_fields || 0);
        const high = Number(village.high_risk || 0);
        const medium = Number(village.medium_risk || 0);
        const low = Number(village.low_risk || 0);

        const barHeight = (total / maxFields) * 100;

        const lowHeight = total > 0 ? (low / total) * 100 : 0;
        const mediumHeight = total > 0 ? (medium / total) * 100 : 0;
        const highHeight = total > 0 ? (high / total) * 100 : 0;

        return `
            <div class="village-column">
                <div class="village-bar"
                     style="height:${barHeight}%"
                     role="img"
                     aria-label="${escapeHTML(village.village_name)}: ${high} high, ${medium} medium, ${low} low risk fields">

                    <span class="village-low"
                          style="height:${lowHeight}%"></span>

                    <span class="village-medium"
                          style="height:${mediumHeight}%"></span>

                    <span class="village-high"
                          style="height:${highHeight}%"></span>
                </div>
            </div>
        `;
    }).join("");

    const labels = villages.map(village => `
        <div class="village-x-label">
            ${escapeHTML(village.village_name)}
        </div>
    `).join("");

    chart.innerHTML = `
        <div class="village-chart-shell">
            <div class="village-chart-area">
                <div class="village-plot">
                    ${columns}
                </div>

                <div class="village-x-labels">
                    ${labels}
                </div>
            </div>
        </div>
    `;

    updateDistrictSummary(villages);
}

async function loadVillageRisk(district) {

    const requestId = ++villageRequestId;

    const chart = document.getElementById("villageRiskChart");
    const status = document.getElementById("villageRiskStatus");
    const label = document.getElementById("villageDistrictLabel");

    chart.innerHTML =
        '<p class="village-status loading">Loading village risk data...</p>';

    status.textContent = "";
    status.className = "village-status";
    label.textContent = `District: ${district}`;

    try {
        const response = await fetch(
            `${API_BASE_URL}/dashboard/village-risk?district=${encodeURIComponent(district)}`
        );

        if (!response.ok) {
            const errorData = await response.json().catch(() => ({}));

            throw new Error(
                errorData.detail || `API request failed (${response.status})`
            );
        }

        const data = await response.json();

        // Ignore outdated responses.
        if (requestId !== villageRequestId) return;

        const villages = data.villages || [];

        renderVillageRisk(villages);

        status.textContent =
            `${data.total_villages} villages · ` +
            `${villages.reduce((sum, v) => sum + Number(v.total_fields || 0), 0)} fields`;

    } catch (error) {

        if (requestId !== villageRequestId) return;

        chart.innerHTML =
            '<p class="village-status error">Unable to load village risk data.</p>';

        status.textContent =
            `${error.message}. Check that FastAPI is running and the API URL is correct.`;

        status.className = "village-status error";

        updateDistrictSummary([]);

        console.error("Village risk API error:", error);
    }
}

// --------------------------------------------------
// SOIL MOISTURE OVERVIEW
// --------------------------------------------------

function renderMoistureTrend(trend) {
    const chart = document.getElementById("moistureTrend");

    if (!Array.isArray(trend) || trend.length === 0) {
        chart.innerHTML = `
            <p style="font-size:12px;color:#718078;padding-top:20px">
                No historical moisture data available.
            </p>
        `;
        return;
    }

    const points = trend
        .map(item => ({
            date: item.date,
            value: item.average_soil_moisture === null ||
                   item.average_soil_moisture === undefined
                ? NaN
                : Number(item.average_soil_moisture)
        }))
        .filter(item => Number.isFinite(item.value))
        .sort((a, b) => new Date(a.date) - new Date(b.date));

    if (points.length === 0) {
        chart.textContent = "No valid moisture readings available.";
        return;
    }

    const width = 340;
    const height = 180;

    const left = 35;
    const right = 325;
    const top = 15;
    const bottom = 135;

    const values = points.map(p => p.value);

    const minValue = Math.min(...values);
    const maxValue = Math.max(...values);

    const range = maxValue - minValue;

    const padding = range === 0
        ? Math.max(maxValue * 0.1, 1)
        : range * 0.2;

    const minY = Math.max(0, minValue - padding);
    const maxY = maxValue + padding;

    const getX = index => {
        if (points.length === 1) return (left + right) / 2;

        return left + (index / (points.length - 1)) * (right - left);
    };

    const getY = value => {
        return bottom -
            ((value - minY) / (maxY - minY)) * (bottom - top);
    };

    const coordinates = points.map((point, index) => ({
        x: getX(index),
        y: getY(point.value),
        value: point.value,
        date: point.date
    }));

    const linePath = coordinates
        .map((point, index) =>
            `${index === 0 ? "M" : "L"} ${point.x} ${point.y}`
        )
        .join(" ");

    const areaPath = points.length > 1
        ? `${linePath} L ${coordinates[coordinates.length - 1].x} ${bottom} L ${coordinates[0].x} ${bottom} Z`
        : "";

    const gridLines = [0, 1, 2].map(index => {
        const y = top + index * ((bottom - top) / 2);

        return `
            <line
                x1="${left}"
                y1="${y}"
                x2="${right}"
                y2="${y}"
                stroke="#e8eee9"
                stroke-width="1"
            />
        `;
    }).join("");

    const circles = coordinates.map(point => `
        <circle
            cx="${point.x}"
            cy="${point.y}"
            r="4"
            fill="#258bce"
            stroke="white"
            stroke-width="2"
        >
            <title>${escapeHTML(point.date)}: ${point.value.toFixed(2)}%</title>
        </circle>
    `).join("");

    const labels = coordinates.map((point, index) => {

        if (
            points.length > 7 &&
            index !== 0 &&
            index !== points.length - 1 &&
            index % Math.ceil(points.length / 5) !== 0
        ) {
            return "";
        }

        const dateLabel = new Date(point.date).toLocaleDateString(
            "en-IN",
            { day: "2-digit", month: "short" }
        );

        return `
            <text
                x="${point.x}"
                y="157"
                text-anchor="middle"
                font-size="9"
                fill="#718078"
            >${escapeHTML(dateLabel)}</text>
        `;
    }).join("");

    chart.innerHTML = `
        <svg
            viewBox="0 0 ${width} ${height}"
            role="img"
            aria-label="Soil moisture trend over time"
        >
            ${gridLines}

            ${
                points.length > 1
                    ? `
                        <path
                            d="${areaPath}"
                            fill="#258bce"
                            opacity="0.10"
                        />

                        <path
                            d="${linePath}"
                            fill="none"
                            stroke="#258bce"
                            stroke-width="2.5"
                            stroke-linecap="round"
                            stroke-linejoin="round"
                        />
                    `
                    : ""
            }

            ${circles}
            ${labels}
        </svg>

        ${
            points.length === 1
                ? `<p style="font-size:10px;color:#718078;text-align:center">
                    More historical readings are needed to show a trend.
                   </p>`
                : ""
        }
    `;
}

async function loadMoisture(district) {

    const requestId = ++moistureRequestId;

    const averageElement =
        document.getElementById("averageMoisture");

    const trendElement =
        document.getElementById("moistureTrend");

    const statusElement =
        document.getElementById("moistureStatus");

    averageElement.textContent = "—";
    trendElement.textContent = "Loading moisture trend...";
    statusElement.textContent = "";

    try {
        const response = await fetch(
            `${API_BASE_URL}/dashboard/moisture?district=${encodeURIComponent(district)}`
        );

        if (!response.ok) {
            throw new Error(`API request failed (${response.status})`);
        }

        const data = await response.json();

        if (requestId !== moistureRequestId) return;

        const average =
            data.average_soil_moisture === null ||
            data.average_soil_moisture === undefined
                ? NaN
                : Number(data.average_soil_moisture);

        averageElement.textContent =
            Number.isFinite(average)
                ? `${average.toFixed(2)}%`
                : "—";

        renderMoistureTrend(data.moisture_trend || []);

        statusElement.textContent =
            `Showing data for ${data.district}`;

    } catch (error) {

        if (requestId !== moistureRequestId) return;

        averageElement.textContent = "—";

        trendElement.textContent =
            "Unable to load moisture trend.";

        statusElement.textContent = error.message;

        console.error("Moisture API error:", error);
    }
}

// --------------------------------------------------
// FIELD TABLE - DATA FROM MYSQL THROUGH FASTAPI
// --------------------------------------------------

async function loadFieldData(district) {

    const requestId = ++fieldRequestId;

    const table = document.getElementById("fieldTable");

    table.innerHTML = `
        <tr>
            <td colspan="10" style="text-align:center;padding:20px;">
                Loading field records...
            </td>
        </tr>
    `;

    fieldRecords = [];
    filteredFieldRecords = [];
    currentPage = 1;

    try {
        const response = await fetch(
            `${API_BASE_URL}/dashboard/fields?district=${encodeURIComponent(district)}`
        );

        if (!response.ok) {
            const errorData = await response.json().catch(() => ({}));

            throw new Error(
                errorData.detail || `API request failed (${response.status})`
            );
        }

        const data = await response.json();

        if (requestId !== fieldRequestId) return;

        fieldRecords = Array.isArray(data.fields) ? data.fields : [];

        populateCropFilter();
        renderFieldTable(fieldRecords);

    } catch (error) {

        if (requestId !== fieldRequestId) return;

        table.innerHTML = `
            <tr>
                <td colspan="10"
                    style="text-align:center;padding:20px;color:#b42318;">
                    Unable to load field records: ${escapeHTML(error.message)}
                </td>
            </tr>
        `;

        console.error("Field data API error:", error);
    }
}

// --------------------------------------------------
// WATER AVAILABILITY OVERVIEW
// --------------------------------------------------

async function loadWaterAvailability(district) {

    const requestId = ++waterRequestId;

    const totalWater =
        document.getElementById("totalAvailableWater");

    const averageWater =
        document.getElementById("averageWaterPerField");

    const status =
        document.getElementById("waterAvailabilityStatus");

    const districtLabel =
        document.getElementById("waterDistrictLabel");

    totalWater.textContent = "—";
    averageWater.textContent = "—";

    status.textContent = "Loading water availability data...";
    districtLabel.textContent = `District: ${district}`;

    try {

        const response = await fetch(
            `${API_BASE_URL}/dashboard/water-availability?district=${encodeURIComponent(district)}`
        );

        if (!response.ok) {
            throw new Error(
                `API request failed (${response.status})`
            );
        }

        const data = await response.json();

        if (requestId !== waterRequestId) return;

        const available =
            data.total_available_water_kl === null ||
            data.total_available_water_kl === undefined
                ? NaN
                : Number(data.total_available_water_kl);

        const average =
            data.average_water_per_field_kl === null ||
            data.average_water_per_field_kl === undefined
                ? NaN
                : Number(data.average_water_per_field_kl);

        // Only display absolute water values.
        // No water availability or shortage percentages are calculated.

        totalWater.textContent =
            Number.isFinite(available)
                ? `${available.toLocaleString("en-IN", {
                    maximumFractionDigits: 2
                })} KL`
                : "—";

        averageWater.textContent =
            Number.isFinite(average)
                ? `${average.toLocaleString("en-IN", {
                    maximumFractionDigits: 2
                })} KL`
                : "—";

        status.textContent =
            `Showing database records for ${data.district}`;

    } catch (error) {

        if (requestId !== waterRequestId) return;

        totalWater.textContent = "—";
        averageWater.textContent = "—";

        status.textContent = error.message;

        console.error("Water availability API error:", error);
    }
}

// --------------------------------------------------
// DYNAMIC CROP FILTER
// --------------------------------------------------

function populateCropFilter() {
    const cropFilter = document.getElementById("cropFilter");
    const previousValue = cropFilter.value;

    const crops = [
        ...new Set(
            fieldRecords
                .map(field => field.crop_type)
                .filter(Boolean)
        )
    ].sort();

    cropFilter.innerHTML = '<option value="all">All Crops</option>';

    crops.forEach(crop => {
        const option = document.createElement("option");

        option.value = crop;
        option.textContent = crop;

        cropFilter.appendChild(option);
    });

    if (crops.includes(previousValue)) {
        cropFilter.value = previousValue;
    }
}

// --------------------------------------------------
// RENDER FIELD TABLE WITH PAGINATION
// --------------------------------------------------

function renderFieldTable(records) {

    const table = document.getElementById("fieldTable");

    if (!records || records.length === 0) {

        table.innerHTML = `
            <tr>
                <td colspan="10"
                    style="text-align:center;padding:20px;">
                    No field records found.
                </td>
            </tr>
        `;

        filteredFieldRecords = [];

        updatePagination();

        return;
    }

    filteredFieldRecords = records;

    displayCurrentPage();

    updatePagination();
}

// --------------------------------------------------
// DISPLAY CURRENT PAGE
// --------------------------------------------------

function displayCurrentPage() {

    const table = document.getElementById("fieldTable");

    const startIndex = (currentPage - 1) * rowsPerPage;

    const endIndex = Math.min(
        startIndex + rowsPerPage,
        filteredFieldRecords.length
    );

    const pageRecords = filteredFieldRecords.slice(
        startIndex,
        endIndex
    );

    const language = document.getElementById("languageSelect").value;

    const text = translations[language] || translations.en;

    function translateRisk(value) {

        const risk = String(value || "").trim().toLowerCase();

        if (risk === "high" || risk === "high risk") {
            return text.high;
        }

        if (risk === "medium" || risk === "medium risk") {
            return text.medium;
        }

        if (risk === "low" || risk === "low risk") {
            return text.low;
        }

        return escapeHTML(value || "—");
    }

    table.innerHTML = pageRecords.map(field => {

        const id = escapeHTML(field.field_id);
        const crop = escapeHTML(field.crop_type);

        const risk = escapeHTML(field.predicted_risk);
        const priority = escapeHTML(field.irrigation_priority);

        const riskClass = getRiskClass(field.predicted_risk);
        const priorityClass = getRiskClass(field.irrigation_priority);

        return `
            <tr data-risk="${risk}"
                data-crop="${crop}">

                <td>${id}</td>

                <td>${crop}</td>

                <td>${formatNumber(field.field_area_acres, 2)}</td>

                <td>${formatNumber(field.soil_moisture_pct)}%</td>

                <td>${formatNumber(field.temperature_c)}°C</td>

                <td>${formatNumber(field.water_available_kl)} KL</td>

                <td>
                    <span class="badge ${riskClass}">
                        ${translateRisk(field.predicted_risk)}
                    </span>
                </td>

                <td>
                    <span class="badge ${priorityClass}">
                        ${translateRisk(field.irrigation_priority)}
                    </span>
                </td>

                <td>
                    ${formatRiskChange(
                        field.high_probability,
                        field.previous_high_probability
                    )}
                </td>

                <td>
                    <button class="view-btn"
                            onclick="viewField('${id}')">
                        ${text.view}
                    </button>
                </td>

            </tr>
        `;

    }).join("");
}

// --------------------------------------------------
// UPDATE PAGINATION CONTROLS
// --------------------------------------------------

function updatePagination() {

    const totalRecords = filteredFieldRecords.length;

    const totalPages = Math.ceil(totalRecords / rowsPerPage);

    const info = document.getElementById("paginationInfo");
    const controls = document.getElementById("paginationControls");

    if (totalRecords === 0) {

        info.textContent = "Showing 0–0 of 0 fields";
        controls.innerHTML = "";

        return;
    }

    const start = (currentPage - 1) * rowsPerPage + 1;

    const end = Math.min(
        currentPage * rowsPerPage,
        totalRecords
    );

    info.textContent =
        `Showing ${start}–${end} of ${totalRecords} fields`;

    let buttons = "";

    buttons += `
        <button
            onclick="changePage(${currentPage - 1})"
            ${currentPage === 1 ? "disabled" : ""}>
            ← Previous
        </button>
    `;

    for (let page = 1; page <= totalPages; page++) {

        buttons += `
            <button
                class="${page === currentPage ? "active" : ""}"
                onclick="changePage(${page})">
                ${page}
            </button>
        `;
    }

    buttons += `
        <button
            onclick="changePage(${currentPage + 1})"
            ${currentPage === totalPages ? "disabled" : ""}>
            Next →
        </button>
    `;

    controls.innerHTML = buttons;
}

// --------------------------------------------------
// CHANGE PAGE
// --------------------------------------------------

function changePage(page) {

    const totalPages = Math.ceil(
        filteredFieldRecords.length / rowsPerPage
    );

    if (page < 1 || page > totalPages) {
        return;
    }

    currentPage = page;

    displayCurrentPage();

    updatePagination();
}

// --------------------------------------------------
// SEARCH AND FILTERS
// --------------------------------------------------

function filterFields() {

    const search = document.getElementById("searchField")
        .value.toLowerCase().trim();

    const crop = document.getElementById("cropFilter").value;

    const risk = document.getElementById("riskFilter").value;

    filteredFieldRecords = fieldRecords.filter(field => {

        const matchesSearch = [
            field.field_id,
            field.crop_type,
            field.predicted_risk,
            field.irrigation_priority
        ].some(value =>
            String(value || "").toLowerCase().includes(search)
        );

        const matchesCrop =
            crop === "all" || field.crop_type === crop;

        const matchesRisk =
            risk === "all" || field.predicted_risk === risk;

        return matchesSearch && matchesCrop && matchesRisk;

    });

    currentPage = 1;

    if (filteredFieldRecords.length === 0) {

        document.getElementById("fieldTable").innerHTML = `
            <tr>
                <td colspan="10"
                    style="text-align:center;padding:20px;">
                    No matching field records found.
                </td>
            </tr>
        `;

        updatePagination();

        return;
    }

    displayCurrentPage();

    updatePagination();
}

// --------------------------------------------------
// FIELD DETAILS MODAL
// --------------------------------------------------

function viewField(id) {

    const field = fieldRecords.find(
        record => String(record.field_id) === String(id)
    );

    if (!field) return;

    const language =
        document.getElementById("languageSelect").value;

    const p = translations[language].popup;

    const risk = String(field.predicted_risk || "").toLowerCase();

    const riskClass = getRiskClass(field.predicted_risk);
    const priorityClass = getRiskClass(field.irrigation_priority);

    const riskGuidance = {

    high: {
        avoid: [
            p.highAvoid1,
            p.highAvoid2
        ],
        actions: [
            p.highAction1,
            p.highAction2
        ]
    },

    medium: {
        avoid: [
            p.mediumAvoid1,
            p.mediumAvoid2
        ],
        actions: [
            p.mediumAction1,
            p.mediumAction2
        ]
    },

    low: {
        avoid: [
            p.lowAvoid1,
            p.lowAvoid2
        ],
        actions: [
            p.lowAction1,
            p.lowAction2
        ]
    }
};

    const guidance = riskGuidance[risk];

    if (!guidance) {
        alert(p.unavailable);
        return;
    }

    const riskHeading =
        risk === "high" ? p.highHeading :
        risk === "medium" ? p.mediumHeading :
        p.lowHeading;

    document.getElementById("fieldDetails").innerHTML = `

        <div class="risk-explanation">

            <div class="risk-heading">

                <span>${p.fieldId}: ${escapeHTML(field.field_id)}</span>

                <span class="badge ${riskClass}">
                    ${escapeHTML(field.predicted_risk)} Risk
                </span>

            </div>

            <p class="crop-info">
                ${p.crop}: <b>${escapeHTML(field.crop_type)}</b>
            </p>

            <div class="manager-attention">

                <h3>${riskHeading}</h3>

                <p>
                    ${p.priority}:
                    <span class="badge ${priorityClass}">
                        ${escapeHTML(field.irrigation_priority || "—")}
                    </span>
                </p>

            </div>

            <div class="risk-explanation">

                <h3>${p.avoid}</h3>

                <div class="reason-list">

                    ${guidance.avoid.map(item => `
                        <div class="reason-item">
                            <span class="reason-icon">⚠️</span>
                            <span>${escapeHTML(item)}</span>
                        </div>
                    `).join("")}

                </div>

            </div>

            <div class="risk-explanation">

                <h3>${p.actions}</h3>

                <div class="reason-list">

                    ${guidance.actions.map(item => `
                        <div class="reason-item">
                            <span class="reason-icon">✓</span>
                            <span>${escapeHTML(item)}</span>
                        </div>
                    `).join("")}

                </div>

            </div>

            <p class="explanation-note">
                ${p.note}
            </p>

            <button class="action-taken-btn"
                onclick="showActionForm('${escapeHTML(field.field_id)}')">
                ${p.actionTaken}
            </button>

            <div id="actionFormArea"></div>

        </div>
    `;

    document.getElementById("fieldModal").style.display = "flex";
}
function showActionForm(fieldId) {

    const language =
        document.getElementById("languageSelect").value;

    const p = translations[language].popup;

    document.getElementById("actionFormArea").innerHTML = `

        <h3>${p.recordAction}</h3>

        <label>${p.selectAction}</label>

        <select id="actionType">
            <option value="">${p.chooseAction}</option>
            <option value="Irrigation arranged">${p.irrigation}</option>
            <option value="Farmer notified">${p.notified}</option>
            <option value="Field inspection completed">${p.inspection}</option>
            <option value="Other">${p.other}</option>
        </select>

        <label>${p.remarks}</label>

        <textarea id="actionRemarks"
            placeholder="${p.remarksPlaceholder}"></textarea>

        <button onclick="saveFieldAction('${fieldId}')">
            ${p.save}
        </button>
    `;
    }
async function saveFieldAction(fieldId) {

    const actionType = document.getElementById("actionType").value;
    const remarks = document.getElementById("actionRemarks").value;

    if (!actionType) {
        alert("Please select an action.");
        return;
    }

    try {
        const response = await fetch(
            `${API_BASE}/dashboard/field-action`,
            {
                method: "POST",
                headers: {
                    "Content-Type": "application/json"
                },
                body: JSON.stringify({
                    field_id: fieldId,
                    action_type: actionType,
                    remarks: remarks
                })
            }
        );

        const result = await response.json();

        if (!response.ok) {
            throw new Error(result.detail || "Failed to save action");
        }

        alert("Action saved successfully!");

        document.getElementById("actionFormArea").innerHTML =
            "<p>✅ Action recorded successfully.</p>";

    } catch (error) {
        alert("Error: " + error.message);
    }
}
function closeModal() {
    document.getElementById("fieldModal").style.display = "none";
}

// Close modal when clicking outside its content.
document.getElementById("fieldModal").addEventListener("click", event => {
    if (event.target.id === "fieldModal") {
        closeModal();
    }
});

// Close modal with Escape key.
document.addEventListener("keydown", event => {
    if (event.key === "Escape") {
        closeModal();
    }
});

// --------------------------------------------------
// DISTRICT CHANGE
// --------------------------------------------------

async function changeDistrict(district) {
     
    updateLastUpdated(new Date().toISOString());
    const requestId = ++districtRequestId;

    let refreshResult = null;

    document.getElementById("locationInput").value =
        district + ", Telangana";

    try {

        const response = await fetch(
            `${API_BASE_URL}/dashboard/refresh-predictions?district=${encodeURIComponent(district)}`,
            {
                method: "POST"
            }
        );

        if (!response.ok) {
            const errorData = await response.json().catch(() => ({}));

            throw new Error(
                errorData.detail ||
                `Prediction refresh failed (${response.status})`
            );
        }

        refreshResult = await response.json();

        console.log("Prediction refresh result:", refreshResult);

    } catch (error) {

        console.error("Prediction refresh error:", error);

        // Continue loading saved data if refresh fails.
    }

    // Ignore an outdated district selection.
    if (requestId !== districtRequestId) return;

    if (
        refreshResult &&
        refreshResult.refreshed_at
    ) {
        updateLastUpdated(refreshResult.refreshed_at);
    }

    await Promise.all([
        loadVillageRisk(district),
        loadFieldData(district),
        loadMoisture(district),
        loadWeather(district),
        loadWaterAvailability(district)
    ]);
}

// --------------------------------------------------
// LOCATION SEARCH - DEMO ONLY
// --------------------------------------------------

function searchLocation() {

    const location = document.getElementById("locationInput")
        .value.trim();

    if (!location) {
        alert("Enter a location first.");
        return;
    }

    const normalized = location.toLowerCase();
    let district = null;

    if (normalized.includes("hyderabad")) {
        district = "Hyderabad";
    }

    if (
        normalized.includes("rangareddy") ||
        normalized.includes("ranga reddy")
    ) {
        district = "Rangareddy";
    }

    if (!district) {
        alert("For this prototype, select Hyderabad or Rangareddy.");
        return;
    }

    document.getElementById("districtSelect").value = district;

    changeDistrict(district);
}

// --------------------------------------------------
// CURRENT LOCATION
// --------------------------------------------------

async function useCurrentLocation() {

    if (!navigator.geolocation) {
        alert("Geolocation is not supported by your browser.");
        return;
    }

    const locationInput = document.getElementById("locationInput");

    locationInput.value = "Detecting location...";

    navigator.geolocation.getCurrentPosition(

        async position => {

            const latitude = position.coords.latitude;
            const longitude = position.coords.longitude;

            console.log("Latitude:", latitude);
            console.log("Longitude:", longitude);

            try {

                const response = await fetch(
                    `https://nominatim.openstreetmap.org/reverse?format=jsonv2&lat=${latitude}&lon=${longitude}&zoom=10&addressdetails=1`
                );

                if (!response.ok) {
                    throw new Error("Unable to identify your district.");
                }

                const data = await response.json();
                const address = data.address || {};

                const districtNames = [
                    address.state_district,
                    address.county,
                    address.city,
                    address.city_district,
                    address.town
                ].filter(Boolean);

                const normalizedNames = districtNames.map(
                    name => name.toLowerCase().replace(/[^a-z]/g, "")
                );

                let district = null;

                if (
                    normalizedNames.some(name =>
                        name.includes("hyderabad")
                    )
                ) {
                    district = "Hyderabad";
                }

                if (
                    normalizedNames.some(name =>
                        name.includes("rangareddy") ||
                        name.includes("rangareddi")
                    )
                ) {
                    district = "Rangareddy";
                }

                if (!district) {
                    locationInput.value =
                        document.getElementById("districtSelect").value +
                        ", Telangana";

                    alert(
                        "Your location was detected, but it is outside the supported districts (Hyderabad and Rangareddy)."
                    );

                    return;
                }

                document.getElementById("districtSelect").value = district;

                changeDistrict(district);

                console.log("Detected district:", district);

            } catch (error) {

                locationInput.value =
                    document.getElementById("districtSelect").value +
                    ", Telangana";

                alert("Unable to identify your district. Please try again.");

                console.error("Reverse geocoding error:", error);
            }

        },

        error => {

            locationInput.value =
                document.getElementById("districtSelect").value +
                ", Telangana";

            alert(
                "Location permission denied or location unavailable. Please enable location access in your browser."
            );

            console.error(error);
        }
    );
}

// --------------------------------------------------
// DISTRICT WEATHER
// --------------------------------------------------

async function loadWeather(district) {

    const requestId = ++weatherRequestId;

    const temperature =
        document.getElementById("weatherTemperature");

    const location =
        document.getElementById("weatherLocation");

    const humidity =
        document.getElementById("weatherHumidity");

    const rainfall =
        document.getElementById("weatherRainfall");

    const forecast =
        document.getElementById("weatherForecast");

    const status =
        document.getElementById("weatherStatus");

    temperature.textContent = "— °C";
    location.textContent = "Loading weather...";
    humidity.textContent = "— %";
    rainfall.textContent = "— mm";
    forecast.textContent = "— mm";
    status.textContent = "";

    try {

        const response = await fetch(
            `${API_BASE_URL}/dashboard/weather?district=${encodeURIComponent(district)}`
        );

        if (!response.ok) {
            throw new Error(`Weather API failed (${response.status})`);
        }

        const data = await response.json();

        // Ignore outdated weather responses.
        if (requestId !== weatherRequestId) return;

        // Null-safe weather values.
        temperature.textContent =
            data.temperature !== null &&
            data.temperature !== undefined &&
            data.temperature !== ""
                ? `${Number(data.temperature).toFixed(1)} °C`
                : "— °C";

        location.textContent =
            `${getWeatherCondition(data.weather_code)} · ${data.district}`;

        humidity.textContent =
            data.humidity !== null &&
            data.humidity !== undefined &&
            data.humidity !== ""
                ? `${Number(data.humidity).toFixed(0)} %`
                : "— %";

        rainfall.textContent =
            data.rainfall_last_7d !== null &&
            data.rainfall_last_7d !== undefined &&
            data.rainfall_last_7d !== ""
                ? `${Number(data.rainfall_last_7d).toFixed(1)} mm`
                : "— mm";

        forecast.textContent =
            data.rainfall_forecast_3d !== null &&
            data.rainfall_forecast_3d !== undefined &&
            data.rainfall_forecast_3d !== ""
                ? `${Number(data.rainfall_forecast_3d).toFixed(1)} mm`
                : "— mm";

        status.textContent =
            data.last_updated
                ? `Weather data updated: ${data.last_updated}`
                : "Weather data loaded.";

        // Update dashboard Last Updated timestamp
        if (data.last_updated) {
            updateLastUpdated(data.last_updated);
        }

    } catch (error) {

        if (requestId !== weatherRequestId) return;

        temperature.textContent = "— °C";
        humidity.textContent = "— %";
        rainfall.textContent = "— mm";
        forecast.textContent = "— mm";

        location.textContent = "Weather unavailable";
        status.textContent = error.message;

        console.error("Weather API error:", error);
    }
}

// --------------------------------------------------
// REFRESH DASHBOARD
// --------------------------------------------------

function refreshDashboard() {
    const district = document.getElementById("districtSelect").value;
    changeDistrict(district);
}

// --------------------------------------------------
// INITIAL LOAD
// --------------------------------------------------

document.addEventListener("DOMContentLoaded", () => {
    const district = document.getElementById("districtSelect").value;
    changeDistrict(district);
});

// --------------------------------------------------
// WEATHER CONDITION
// --------------------------------------------------

function getWeatherCondition(code) {

    const conditions = {
        0: "Clear sky ☀️",
        1: "Mainly clear 🌤️",
        2: "Partly cloudy ⛅",
        3: "Overcast ☁️",
        45: "Fog 🌫️",
        48: "Depositing rime fog 🌫️",
        51: "Light drizzle 🌦️",
        53: "Moderate drizzle 🌦️",
        55: "Dense drizzle 🌧️",
        61: "Slight rain 🌧️",
        63: "Moderate rain 🌧️",
        65: "Heavy rain 🌧️",
        71: "Slight snowfall ❄️",
        73: "Moderate snowfall ❄️",
        75: "Heavy snowfall ❄️",
        80: "Rain showers 🌦️",
        81: "Moderate rain showers 🌧️",
        82: "Violent rain showers ⛈️",
        95: "Thunderstorm ⛈️",
        96: "Thunderstorm with hail ⛈️",
        99: "Thunderstorm with heavy hail ⛈️"

    };

    return conditions[code] || "Weather unavailable";
}

// ===============================
// LANGUAGE TRANSLATION
// ===============================

const translations = {

    en: {
        dashboard: "Crop Stress Prediction & Irrigation Prioritization",
        totalFields: "Total Fields",
        highRisk: "High Risk",
        mediumRisk: "Medium Risk",
        lowRisk: "Low Risk",
        villageRisk: "Village-wise Risk Distribution",
        soilMoisture: "Soil Moisture Overview",
        weather: "Weather & Drought Indicator",
        waterAvailability: "Water Availability Overview",
        fieldPredictions: "Field Predictions & Irrigation Priorities",
        fieldId: "Field ID",
        cropType: "Crop Type",
        area: "Area (Acres)",
        temperature: "Temperature (°C)",
        predictedRisk: "Predicted Risk",
        priority: "Priority",
        actions: "Actions",
        search: "🔍 Search fields...",
        allCrops: "All Crops",
        allRisk: "All Risk Levels",
        avgMoisture: "Avg Soil Moisture",
        humidity: "Humidity",
        last7Days: "Last 7 Days",
        next3Days: "Next 3 Days",
        rainfall: "Rainfall",
        forecastRainfall: "Forecast Rainfall",
        totalAvailable: "Total Available Water",
        averageWater: "Average Water per Field",
        waterMonitoring: "Water Monitoring",
        waterMessage: "Water figures are based on recorded field data. Monitor high-risk fields to guide irrigation priorities.",
        currentLocation: "Current Location",
        useLocation: "◎ Use My Location",
        lastUpdated: "Last Updated",
        riskChange: "Risk Change",
        soilMoistureColumn: "Soil Moisture (%)",
        waterColumn: "Water Available (KL)",
        language: "Language",
        
        high: "High",
        medium: "Medium",
        low: "Low",
        view: "◉ View",
        popup: {
    fieldId: "Field ID",
    crop: "Crop",
    highHeading: "High Risk - Immediate Attention Required",
    mediumHeading: "Medium Risk - Monitor Closely",
    lowHeading: "Low Risk - Routine Monitoring",
    priority: "Irrigation Priority",
    avoid: "🚫 What to Avoid",
    actions: "💧 Recommended Manager Actions",
    note: "These are general irrigation management recommendations based on the predicted risk category. Verify actual field conditions before making irrigation decisions.",
    actionTaken: "Action Taken",
    recordAction: "Record Action Taken",
    selectAction: "Select Action:",
    chooseAction: "Select an action",
    irrigation: "Irrigation arranged",
    notified: "Farmer notified",
    inspection: "Field inspection completed",
    other: "Other",
    remarks: "Remarks:",
    remarksPlaceholder: "Enter action details...",
    save: "Save Action",
    unavailable: "Risk guidance is not available for this field.",
    highAvoid1: "Avoid delaying field inspection when stress indicators are high.",
highAvoid2: "Avoid allocating water to lower-priority fields before urgent requirements are reviewed.",
highAction1: "Prioritize this field for inspection.",
highAction2: "Verify soil moisture and available water before irrigation.",

mediumAvoid1: "Avoid ignoring gradual changes in soil moisture.",
mediumAvoid2: "Avoid postponing routine field monitoring.",
mediumAction1: "Monitor soil moisture regularly.",
mediumAction2: "Review weather and rainfall forecasts.",

lowAvoid1: "Avoid unnecessary irrigation when soil moisture is adequate.",
lowAvoid2: "Avoid allocating excessive water to this field.",
lowAction1: "Continue routine field monitoring.",
lowAction2: "Maintain efficient water allocation.",
}
    },

    te: {
        dashboard: "పంట ఒత్తిడి అంచనా మరియు నీటిపారుదల ప్రాధాన్యత",
        totalFields: "మొత్తం పొలాలు",
        highRisk: "అధిక ప్రమాదం",
        mediumRisk: "మధ్యస్థ ప్రమాదం",
        lowRisk: "తక్కువ ప్రమాదం",
        villageRisk: "గ్రామాల వారీగా ప్రమాద పంపిణీ",
        soilMoisture: "నేల తేమ వివరాలు",
        weather: "వాతావరణం మరియు కరువు సూచిక",
        waterAvailability: "నీటి లభ్యత వివరాలు",
        fieldPredictions: "పొలాల అంచనాలు మరియు నీటిపారుదల ప్రాధాన్యతలు",
        fieldId: "పొలం ID",
        cropType: "పంట రకం",
        area: "విస్తీర్ణం (ఎకరాలు)",
        temperature: "ఉష్ణోగ్రత (°C)",
        predictedRisk: "అంచనా ప్రమాదం",
        priority: "ప్రాధాన్యత",
        actions: "చర్యలు",
        search: "పొలాలను వెతకండి...",
        allCrops: "అన్ని పంటలు",
        allRisk: "అన్ని ప్రమాద స్థాయిలు",
        avgMoisture: "సగటు నేల తేమ",
        humidity: "తేమ",
        last7Days: "గత 7 రోజులు",
        next3Days: "తదుపరి 3 రోజులు",
        rainfall: "వర్షపాతం",
        forecastRainfall: "వర్షపాతం అంచనా",
        totalAvailable: "మొత్తం అందుబాటులో ఉన్న నీరు",
        averageWater: "ఒక్కో పొలానికి సగటు నీరు",
        waterMonitoring: "నీటి పర్యవేక్షణ",
        waterMessage: "నీటి వివరాలు నమోదు చేసిన పొలం డేటా ఆధారంగా ఉంటాయి. అధిక ప్రమాదం ఉన్న పొలాలకు ప్రాధాన్యత ఇవ్వండి.",
        currentLocation: "ప్రస్తుత స్థానం",
        useLocation: "◎ నా స్థానాన్ని ఉపయోగించండి",
        lastUpdated: "చివరిగా నవీకరించబడింది",
        riskChange: "ప్రమాదంలో మార్పు",
        soilMoistureColumn: "నేల తేమ (%)",
        waterColumn: "అందుబాటులో ఉన్న నీరు (KL)",
        language: "భాష",
        
        high: "అధిక",
        medium: "మధ్యస్థ",
        low: "తక్కువ",
        view: "◉ చూడండి",
        popup: {
    fieldId: "పొలం ID",
    crop: "పంట",
    highHeading: "అధిక ప్రమాదం - తక్షణ శ్రద్ధ అవసరం",
    mediumHeading: "మధ్యస్థ ప్రమాదం - జాగ్రత్తగా పర్యవేక్షించండి",
    lowHeading: "తక్కువ ప్రమాదం - సాధారణ పర్యవేక్షణ",
    priority: "నీటిపారుదల ప్రాధాన్యత",
    avoid: "🚫 నివారించాల్సినవి",
    actions: "💧 మేనేజర్ సూచించిన చర్యలు",
    note: "ఇవి అంచనా వేసిన ప్రమాద స్థాయి ఆధారంగా ఇచ్చిన సాధారణ నీటిపారుదల సూచనలు. నిర్ణయం తీసుకునే ముందు పొలం పరిస్థితులను పరిశీలించండి.",
    actionTaken: "తీసుకున్న చర్య",
    recordAction: "తీసుకున్న చర్యను నమోదు చేయండి",
    selectAction: "చర్యను ఎంచుకోండి:",
    chooseAction: "చర్యను ఎంచుకోండి",
    irrigation: "నీటిపారుదల ఏర్పాటు చేయబడింది",
    notified: "రైతుకు సమాచారం ఇచ్చారు",
    inspection: "పొలం పరిశీలన పూర్తయింది",
    other: "ఇతర",
    remarks: "వివరాలు:",
    remarksPlaceholder: "చర్య వివరాలను నమోదు చేయండి...",
    save: "చర్యను సేవ్ చేయండి",
    unavailable: "ఈ పొలానికి ప్రమాద సూచనలు అందుబాటులో లేవు.",
    highAvoid1: "పంట ఒత్తిడి సూచనలు ఎక్కువగా ఉన్నప్పుడు పొలాన్ని పరిశీలించడం ఆలస్యం చేయవద్దు.",
highAvoid2: "అత్యవసర అవసరాలను పరిశీలించకుండా తక్కువ ప్రాధాన్యత ఉన్న పొలాలకు నీటిని కేటాయించవద్దు.",
highAction1: "ఈ పొలాన్ని పరిశీలించడానికి మొదటి ప్రాధాన్యత ఇవ్వండి.",
highAction2: "నీటిపారుదల ముందు నేల తేమ మరియు అందుబాటులో ఉన్న నీటిని తనిఖీ చేయండి.",

mediumAvoid1: "నేల తేమలో క్రమంగా వచ్చే మార్పులను నిర్లక్ష్యం చేయవద్దు.",
mediumAvoid2: "సాధారణ పొలం పర్యవేక్షణను వాయిదా వేయవద్దు.",
mediumAction1: "నేల తేమను క్రమం తప్పకుండా పర్యవేక్షించండి.",
mediumAction2: "వాతావరణం మరియు వర్షపాతం అంచనాలను పరిశీలించండి.",

lowAvoid1: "నేలలో తగినంత తేమ ఉన్నప్పుడు అనవసరంగా నీటిపారుదల చేయవద్దు.",
lowAvoid2: "ఈ పొలానికి అవసరానికి మించి నీటిని కేటాయించవద్దు.",
lowAction1: "సాధారణ పొలం పర్యవేక్షణ కొనసాగించండి.",
lowAction2: "నీటిని సమర్థవంతంగా కేటాయించండి.",
}
    },

    hi: {
        dashboard: "फसल तनाव पूर्वानुमान और सिंचाई प्राथमिकता",
        totalFields: "कुल खेत",
        highRisk: "उच्च जोखिम",
        mediumRisk: "मध्यम जोखिम",
        lowRisk: "कम जोखिम",
        villageRisk: "गाँव के अनुसार जोखिम वितरण",
        soilMoisture: "मिट्टी की नमी का विवरण",
        weather: "मौसम और सूखा संकेतक",
        waterAvailability: "पानी की उपलब्धता का विवरण",
        fieldPredictions: "खेत की भविष्यवाणी और सिंचाई प्राथमिकताएँ",
        fieldId: "खेत ID",
        cropType: "फसल का प्रकार",
        area: "क्षेत्रफल (एकड़)",
        temperature: "तापमान (°C)",
        predictedRisk: "अनुमानित जोखिम",
        priority: "प्राथमिकता",
        actions: "कार्रवाई",
        search: "खेत खोजें...",
        allCrops: "सभी फसलें",
        allRisk: "सभी जोखिम स्तर",
        avgMoisture: "औसत मिट्टी की नमी",
        humidity: "आर्द्रता",
        last7Days: "पिछले 7 दिन",
        next3Days: "अगले 3 दिन",
        rainfall: "वर्षा",
        forecastRainfall: "वर्षा का पूर्वानुमान",
        totalAvailable: "कुल उपलब्ध पानी",
        averageWater: "प्रति खेत औसत पानी",
        waterMonitoring: "जल निगरानी",
        waterMessage: "पानी के आँकड़े दर्ज किए गए खेत के डेटा पर आधारित हैं। उच्च जोखिम वाले खेतों को प्राथमिकता दें।",
        currentLocation: "वर्तमान स्थान",
        useLocation: "◎ मेरा स्थान उपयोग करें",
        lastUpdated: "अंतिम अपडेट",
        riskChange: "जोखिम में बदलाव",
        soilMoistureColumn: "मिट्टी की नमी (%)",
        waterColumn: "उपलब्ध पानी (KL)",
        language: "भाषा",
       
        high: "उच्च",
        medium: "मध्यम",
        low: "कम",
        view: "◉ देखें",
       popup: {
    fieldId: "खेत ID",
    crop: "फसल",
    highHeading: "उच्च जोखिम - तुरंत ध्यान देने की आवश्यकता",
    mediumHeading: "मध्यम जोखिम - ध्यान से निगरानी करें",
    lowHeading: "कम जोखिम - नियमित निगरानी",
    priority: "सिंचाई प्राथमिकता",
    avoid: "🚫 किन चीज़ों से बचें",
    actions: "💧 प्रबंधक के लिए सुझाए गए कार्य",
    note: "ये अनुमानित जोखिम स्तर के आधार पर सामान्य सिंचाई सुझाव हैं। निर्णय लेने से पहले खेत की वास्तविक स्थिति जाँचें।",
    actionTaken: "की गई कार्रवाई",
    recordAction: "की गई कार्रवाई दर्ज करें",
    selectAction: "कार्रवाई चुनें:",
    chooseAction: "एक कार्रवाई चुनें",
    irrigation: "सिंचाई की व्यवस्था की गई",
    notified: "किसान को सूचित किया गया",
    inspection: "खेत का निरीक्षण पूरा हुआ",
    other: "अन्य",
    remarks: "टिप्पणियाँ:",
    remarksPlaceholder: "कार्रवाई का विवरण दर्ज करें...",
    save: "कार्रवाई सेव करें",
    unavailable: "इस खेत के लिए जोखिम संबंधी सुझाव उपलब्ध नहीं हैं।",
    highAvoid1: "तनाव के संकेत अधिक होने पर खेत का निरीक्षण करने में देरी न करें।",
highAvoid2: "जरूरी आवश्यकताओं की समीक्षा किए बिना कम प्राथमिकता वाले खेतों को पानी न दें।",
highAction1: "इस खेत को निरीक्षण के लिए प्राथमिकता दें।",
highAction2: "सिंचाई से पहले मिट्टी की नमी और उपलब्ध पानी की जाँच करें।",

mediumAvoid1: "मिट्टी की नमी में धीरे-धीरे होने वाले बदलावों को नज़रअंदाज़ न करें।",
mediumAvoid2: "नियमित खेत निगरानी को टालें नहीं।",
mediumAction1: "मिट्टी की नमी की नियमित निगरानी करें।",
mediumAction2: "मौसम और वर्षा के पूर्वानुमान की समीक्षा करें।",

lowAvoid1: "मिट्टी में पर्याप्त नमी होने पर अनावश्यक सिंचाई न करें।",
lowAvoid2: "इस खेत को आवश्यकता से अधिक पानी न दें।",
lowAction1: "नियमित खेत निगरानी जारी रखें।",
lowAction2: "पानी का कुशल उपयोग सुनिश्चित करें।",
}
    }

};

function changeLanguage(language) {

    document.documentElement.lang = language;

    const text = translations[language];

    document.querySelectorAll("[data-i18n]").forEach(element => {

        const key = element.getAttribute("data-i18n");

        if (text[key]) {
            element.textContent = text[key];
        }

    });
        document.querySelectorAll("[data-i18n-placeholder]").forEach(element => {
        const key = element.getAttribute("data-i18n-placeholder");

        if (text[key]) {
            element.placeholder = text[key];
        }
    });
        if (typeof displayCurrentPage === "function") {
        displayCurrentPage();
    }

}