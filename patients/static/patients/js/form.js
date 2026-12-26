// "+ Add" under each document heading adds another file picker (and a remove button).
(function () {
    document.querySelectorAll(".upload-group").forEach(function (group) {
        var rows = group.querySelector(".upload-rows");
        var field = group.getAttribute("data-field");

        group.addEventListener("click", function (event) {
            var add = event.target.closest(".add-row");
            var remove = event.target.closest(".remove-row");

            if (add) {
                var row = document.createElement("div");
                row.className = "upload-row";

                var input = document.createElement("input");
                input.type = "file";
                input.name = field;
                input.accept = ".pdf,.jpg,.jpeg,.png,.webp,.doc,.docx";
                input.setAttribute("aria-label", group.querySelector("h3").textContent);

                var btn = document.createElement("button");
                btn.type = "button";
                btn.className = "btn btn-small btn-ghost remove-row";
                btn.textContent = "Remove";

                row.appendChild(input);
                row.appendChild(btn);
                rows.appendChild(row);
                input.focus();
            }

            if (remove) {
                remove.closest(".upload-row").remove();
            }
        });
    });
})();
