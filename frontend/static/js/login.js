
document.addEventListener("DOMContentLoaded", () => {

    const passwordInput =
        document.getElementById("password");

    const toggleButton =
        document.getElementById("password-toggle");

    if (!passwordInput || !toggleButton) {
        return;
    }

    toggleButton.hidden = false;

    toggleButton.addEventListener("click", () => {

        const showPassword =
            passwordInput.type === "password";

        passwordInput.type =
            showPassword ? "text" : "password";

        toggleButton.textContent =
            showPassword ? "Hide" : "Show";

        toggleButton.setAttribute(
            "aria-pressed",
            String(showPassword)
        );

        toggleButton.setAttribute(
            "aria-label",
            showPassword
                ? "Hide password"
                : "Show password"
        );

    });

});
