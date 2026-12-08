import { Tooltip } from "bootstrap";
import { initToast, initTooltip, throwSmallToast } from "../../utils/notification";
import { initSamplesTable, TableController } from "../../utils/table-controller";
import {
  deleteSelectedSamples,
  getSimilarSamplesAndCheckRows,
  initSetSampleQc,
  removeSamplesFromGroup,
} from "../../core/actions/sample-actions";
import { clusterSamples } from "../../core/actions/cluster-actions";
import { GroupList } from "../../components/group-list";
import { GroupSelector } from "../../components/group-selector";
import { User } from "../../core/models/User";
import { BasketState } from "../../core/state/basket-state";
import { SampleBasketCounter } from "../../components/samples-basket-counter";
import { BasketComponent } from "../../components/sample-basket";
import { createGroupViewApi, GroupViewApi } from "./api";
import { ApiSampleQcStatus } from "../../core/types";
import { onEvent } from "../../utils/event-bus";

import "../../components/group-list";
import "../../components/group-selector";
import "../../components/spinner-element";
import "../../utils/choice-select";

const sampleTableConfig = (exportVisibleColumnsOnly: boolean) => ({
  select: true,
  layout: {
    top1Start: {
      buttons: [
        {
          extend: "selectAll" as const,
          selectorModifier: { search: "applied" as const },
        },
        "selectNone",
        {
          extend: "showSelected",
          text: '<i class="bi bi-square" aria-hidden="true"></i><i class="bi bi-check-square" aria-hidden="true"></i> Show only selected',
        },
      ],
    },
    top1End: {
      buttons: [
        {
          extend: "colvis",
          text: "Columns",
          align: "button-right",
          collectionLayout: "column-visibility-menu",
          columns: ':not([data-column-id="sample_id"])',
        },
        ...["copy", "csv", "excel"].map((extend) => ({
          extend,
          exportOptions: {
            columns: exportVisibleColumnsOnly ? ":visible" : "",
            orthogonal: "export",
          },
        })),
      ],
    },
    top2Start: "searchBuilder",
  },
  lengthMenu: [
    [10, 25, 50, 100, -1],
    [10, 25, 50, 100, "All"],
  ],
  scrollX: true,
  pageLength: 50,
});

function updateQcTableCells(
  table: TableController,
  status: ApiSampleQcStatus,
  sampleIds: string[],
): void {
  const cells = table.updateCells(sampleIds, "qc_status", (cell) => {
    const statusElement = document.createElement("span");
    statusElement.classList.add("fw-light");
    if (status.status === "passed") statusElement.classList.add("text-success");
    if (status.status === "failed") statusElement.classList.add("text-danger");
    statusElement.textContent = status.status;
    // Keep the search value in sync with the visible status after QC edits.
    cell.dataset.search = status.status;
    cell.replaceChildren(statusElement);

    let tooltipText = status.comment || status.action;
    if (status.action && status.comment) {
      tooltipText = `Action: ${status.action} - ${status.comment}`;
    }
    if (tooltipText) {
      const tooltip = document.createElement("i");
      tooltip.classList.add("bi", "bi-info-circle");
      tooltip.dataset.bsToggle = "tooltip";
      tooltip.dataset.bsPlacement = "top";
      tooltip.dataset.bsTitle = tooltipText;
      cell.appendChild(document.createTextNode(" "));
      cell.appendChild(tooltip);
    }
  });
  cells.forEach((cell) => initTooltip(cell));
}

function showSampleTable(table?: TableController): void {
  document.getElementById("sample-table-loading")?.remove();
  document.getElementById("sample-table-container")?.classList.remove("d-none");
  table?.getTable().columns.adjust();
}

function initMembershipCellRefresh(table: TableController, api: GroupViewApi) {
  const badgeTemplate = document.querySelector<HTMLTemplateElement>("#group-membership-badge-template");
  if (!badgeTemplate) return;

  let refresh = Promise.resolve();
  onEvent<{ sampleIds: string[] }>("samples:group-memberships-changed", ({ detail: { sampleIds } }) => {
    if (!sampleIds.length) return;
    // Apply refreshes in order so an earlier response cannot overwrite a later edit.
    refresh = refresh.then(async () => {
      const { data } = await api.getSamplesDetails({ sid: sampleIds, fields: ["sample_id", "groups"], limit: 0 });
      const memberships = new Map(data.map(({ sample_id, groups }) => [sample_id, groups ?? []]));
      table.updateCells([...memberships.keys()], "groups", (cell, sampleId) => {
        cell.querySelectorAll('[data-bs-toggle="tooltip"]').forEach((badge) => Tooltip.getInstance(badge)?.dispose());
        cell.replaceChildren();
        for (const group of memberships.get(sampleId)) {
          const fragment = badgeTemplate.content.cloneNode(true) as DocumentFragment;
          const badge = fragment.querySelector<HTMLElement>(".badge");
          badge.textContent = group.display_name;
          badge.title = group.display_name;
          cell.append(fragment, " ");
        }
      });
    }).catch((error) => {
      console.error("Refreshing sample group memberships failed", error);
      throwSmallToast("Could not refresh the Groups column. Reload the page to see current memberships.", "warning");
    });
  });
}

function initBasket(api: GroupViewApi): BasketState | void {
  const basketElement = document.querySelector("#basket-content") as HTMLElement;
  const counterElement = document.querySelector("#basket-counter-container") as HTMLElement;
  if (!basketElement && !counterElement) {
    console.error("No DOM element for the basket found!");
    return;
  }

  const basketState = new BasketState();
  const basketCounter = new SampleBasketCounter();
  basketCounter.basketState = basketState;
  counterElement.appendChild(basketCounter);

  const basketComponent = new BasketComponent(basketState, api.getSamplesDetails.bind(api), {
    removeButton: document.getElementById("remove-failed-qc-from-basket-btn") as HTMLButtonElement,
  }, api.validateAlleleClustering.bind(api));
  const clusterButton = document.querySelector("#basket-cluster-samples .btn") as HTMLButtonElement;
  if (clusterButton) {
    clusterButton.disabled = true;
    basketComponent.addEventListener("basket:ready-change", () => {
      clusterButton.disabled = !basketComponent.canCluster;
      document.querySelectorAll<HTMLLinkElement>("#basket-cluster-samples a").forEach((link) => {
        const disabled = !basketComponent.canClusterWith(link.getAttribute("data-bi-typing-method"));
        link.classList.toggle("disabled", disabled);
        link.setAttribute("aria-disabled", String(disabled));
        link.tabIndex = disabled ? -1 : 0;
      });
    });
  }
  basketElement.appendChild(basketComponent);

  const clusterBtns = document.querySelectorAll("#basket-cluster-samples a") as NodeListOf<HTMLLinkElement>;
  clusterBtns.forEach((element) => {
    element.onclick = (event) => {
      event.preventDefault();
      if (basketComponent.canClusterWith(element.getAttribute("data-bi-typing-method"))) clusterSamples(element, basketState.getSampleIds(), api);
    };
  });

  for (const buttonId of ["clear-basket-btn", "empty-basket-btn"]) {
    const clearBasketBtn = document.getElementById(buttonId) as HTMLButtonElement;
    if (clearBasketBtn) {
      clearBasketBtn.onclick = () => {
        basketState.clear();
      };
    }
  }

  const offcanvas = document.getElementById("basket-offcanvas");
  if (offcanvas) {
    offcanvas.addEventListener("show.bs.offcanvas", () => {
      basketComponent.render();
    });
  }

  return basketState;
}

export async function initGroupView(
  groupId: string | null,
  bonsaiApiUrl: string,
  accessToken: string,
  refreshToken: string,
  exportVisibleColumnsOnly = false,
): Promise<void> {
  const api = createGroupViewApi(bonsaiApiUrl, accessToken, refreshToken);
  const basket = initBasket(api);
  if (!basket) {
    console.error("Something went wrong when initialize the basket");
    showSampleTable();
    return;
  }

  const headers = document.querySelectorAll<HTMLTableCellElement>("#sample-table thead th");
  const defaultSort = document.getElementById("sample-table")?.dataset.defaultSort;
  // Columns that expose plain data-search values for exact status filtering.
  // Add similar column IDs here; keep their data-search values current after edits.
  const directSearchColumnIds = [
    "qc_status",
  ];
  const selectionCount = document.createElement("span");
  selectionCount.className = "text-muted ms-2 text-nowrap";
  selectionCount.setAttribute("role", "status");
  selectionCount.setAttribute("data-test-id", "sample-selection-count");
  const baseTableConfig = sampleTableConfig(exportVisibleColumnsOnly);
  const tableConfig = {
    ...baseTableConfig,
    preDrawCallback: function () {
      const body = this.api().table().body();
      body.querySelectorAll('[data-bs-toggle="tooltip"][aria-describedby]').forEach((trigger) => {
        Tooltip.getInstance(trigger)?.hide();
      });
    },
    drawCallback: function () {
      initTooltip(this.api().table().body());
    },
    layout: {
      ...baseTableConfig.layout,
      topStart: ["pageLength", selectionCount],
    },
    columnDefs: [{
      targets: directSearchColumnIds.map((columnId) => `[data-column-id="${columnId}"]`),
      searchBuilder: { orthogonal: { display: "display", search: "search" } },
    }],
    searchBuilder: {
      columns: Array.from(headers).flatMap((cell, idx) =>
        cell.dataset.filterable === "true" ? [idx] : [],
      ),
    },
  };
  headers.forEach((cell, idx) => {
    if (defaultSort && cell.dataset.columnId === defaultSort) {
      tableConfig["order"] = [[idx, "desc"]];
    }
  });

  let table: TableController;
  try {
    table = initSamplesTable("sample-table", tableConfig);
  } catch (error) {
    showSampleTable();
    throw error;
  }
  const updateSelectionCount = () => {
    const dt = table.getTable();
    const selected = dt.rows({ selected: true }).count();
    const shown = dt.rows({ search: "applied" }).count();
    selectionCount.textContent = `${shown} ${shown === 1 ? "row" : "rows"} shown` +
      (selected > 0 ? ` · ${selected} ${selected === 1 ? "row" : "rows"} selected` : "");
  };
  table.getTable().on("select deselect draw", updateSelectionCount);
  updateSelectionCount();
  showSampleTable(table);
  const userInfo = await api.getUserInfo();
  const user = new User(userInfo);
  initToast();
  initTooltip();

  const groupList = document.createElement("group-list") as GroupList;
  groupList.getGroupInfo = api.getGroups;
  groupList.isAdmin = user.isAdmin;

  const groupContainer = document.getElementById("group-container") as HTMLElement;
  if (groupContainer) groupContainer.appendChild(groupList);

  const addToBasketBtn = document.getElementById("add-to-basket-btn") as HTMLButtonElement;
  if (addToBasketBtn) addToBasketBtn.onclick = () => basket.addSamples(table.getSelectedRows());
  initMembershipCellRefresh(table, api);

  const deleteSamplesBtn = document.getElementById("remove-samples-btn") as HTMLButtonElement;
  if (deleteSamplesBtn) deleteSamplesBtn.onclick = () => deleteSelectedSamples(table, api);

  let filterBySamples = null;
  if (!(groupId === null || groupId === "")) {
    const group = await api.getGroup(groupId);
    if (group.sample_count > 0) {
      try {
        const controller = new AbortController();
        const edges = await api.getMembershipByGroups([groupId], controller.signal);
        const ids = Array.from(new Set(edges.map((e) => e.sample_id)));
        filterBySamples = ids.length === 0 ? null : ids;
      } catch (err) {
        console.error("Failed to load sample-group memberships", err);
      }
    }
  }

  const selectSimilarSamplesBtn = document.getElementById("select-similar-samples-btn") as HTMLButtonElement;
  if (selectSimilarSamplesBtn) {
    selectSimilarSamplesBtn.onclick = () =>
      getSimilarSamplesAndCheckRows(selectSimilarSamplesBtn, table, api, filterBySamples);
  }

  const groupSelectorContainer = document.getElementById("add-samples-to-group-container") as HTMLElement;
  if (groupSelectorContainer) {
    const addToGroupSelector = document.createElement("group-selector") as GroupSelector;
    addToGroupSelector.getGroupInfo = api.getGroups;
    addToGroupSelector.getSelectedSamples = table.getSelectedRows.bind(table);
    addToGroupSelector.getGroupMembership = api.getMembershipsBySamples;
    addToGroupSelector.addToGroup = api.addSamplesToGroup;
    addToGroupSelector.removeFromGroup = api.removeSamplesFromGroup;

    addToGroupSelector.addEventListener("apply:success", (ev: Event) => {
      const { groupIds, sampleIds } = (ev as CustomEvent).detail;
      throwSmallToast(`Added ${sampleIds.length} samples to ${groupIds.length} groups`, "success");
    });

    addToGroupSelector.addEventListener("apply:error", (ev: Event) => {
      const { error } = (ev as CustomEvent).detail;
      console.error("Apply error:", table.getSelectedRows(), error);
      throwSmallToast("Could not update group memberships. Please try again.", "error");
    });

    addToGroupSelector.addEventListener("apply:skipped", (ev: Event) => {
      const { reason } = (ev as CustomEvent).detail;
      const msg =
        reason === "empty"
          ? "No groups or samples selected"
          : reason === "no-samples"
          ? "No samples selected"
          : reason === "no-groups"
          ? "No groups selected"
          : "Nothing to do";
      throwSmallToast(msg, "warning");
    });

    groupSelectorContainer.appendChild(addToGroupSelector);
    table.getTable().on("select deselect", () => {
      addToGroupSelector.onSelectedSamplesChange();
    });
  }

  const qcStatusForm = document.getElementById("qc-form-control") as HTMLButtonElement;
  if (qcStatusForm) {
    initSetSampleQc(
      table.getSelectedRows.bind(table),
      api.setSampleQc.bind(api),
      (status, sampleIds) => updateQcTableCells(table, status, sampleIds),
      qcStatusForm,
    );
  }

  const removeFromGroupBtn = document.getElementById("remove-from-group-btn") as HTMLButtonElement;
  if (removeFromGroupBtn) {
    removeFromGroupBtn.onclick = () => {
      const groupId: string = removeFromGroupBtn.getAttribute("data-bi-group-id");
      removeSamplesFromGroup(groupId, table, api);
    };
  }
}

// Expose for template-level initialization (backwards-compatible global)
Object.assign(window, { initGroupView });
