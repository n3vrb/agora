#![cfg_attr(not(debug_assertions), windows_subsystem = "windows")]

use std::{
    io::{self, BufRead, BufReader},
    os::windows::{
        io::{AsRawHandle, FromRawHandle, OwnedHandle},
        process::CommandExt,
    },
    path::PathBuf,
    process::{Child, Command, Stdio},
    ptr,
    sync::{mpsc, Arc, Mutex},
    thread,
    time::{Duration, Instant},
};

use tauri::{
    menu::{CheckMenuItem, Menu, MenuItem},
    tray::{MouseButton, MouseButtonState, TrayIconBuilder, TrayIconEvent},
    webview::NewWindowResponse,
    AppHandle, Manager, RunEvent, Url, WebviewUrl, WebviewWindowBuilder, WindowEvent,
};
use windows_sys::Win32::{
    System::JobObjects::{
        AssignProcessToJobObject, CreateJobObjectW, JobObjectExtendedLimitInformation,
        SetInformationJobObject, JOBOBJECT_EXTENDED_LIMIT_INFORMATION,
        JOB_OBJECT_LIMIT_KILL_ON_JOB_CLOSE,
    },
    UI::WindowsAndMessaging::{MessageBoxW, MB_ICONERROR},
};
use winreg::{enums::HKEY_CURRENT_USER, RegKey};

const MAIN: &str = "main";
const RUN_KEY: &str = r"Software\Microsoft\Windows\CurrentVersion\Run";
const RUN_VALUE: &str = "Agora";
const CREATE_NO_WINDOW: u32 = 0x08000000;

struct Backend {
    child: Child,
    job: OwnedHandle,
}

impl Drop for Backend {
    fn drop(&mut self) {
        drop(self.child.stdin.take());
        let deadline = Instant::now() + Duration::from_secs(2);
        while Instant::now() < deadline {
            match self.child.try_wait() {
                Ok(Some(_)) => return,
                Ok(None) => thread::sleep(Duration::from_millis(25)),
                Err(_) => break,
            }
        }
        let _ = self.child.kill();
        let _ = self.child.wait();
        // Closing the job also stops any provider subprocesses.
    }
}

impl Backend {
    fn start() -> io::Result<(Self, mpsc::Receiver<Url>)> {
        let executable = std::env::current_exe()?.with_file_name("agora-backend.exe");
        let handle = unsafe { CreateJobObjectW(ptr::null(), ptr::null()) };
        if handle.is_null() {
            return Err(io::Error::last_os_error());
        }
        let job = unsafe { OwnedHandle::from_raw_handle(handle) };
        let mut limits = JOBOBJECT_EXTENDED_LIMIT_INFORMATION::default();
        limits.BasicLimitInformation.LimitFlags = JOB_OBJECT_LIMIT_KILL_ON_JOB_CLOSE;
        let ok = unsafe {
            SetInformationJobObject(
                job.as_raw_handle(),
                JobObjectExtendedLimitInformation,
                (&limits as *const JOBOBJECT_EXTENDED_LIMIT_INFORMATION).cast(),
                std::mem::size_of_val(&limits) as u32,
            )
        };
        if ok == 0 {
            return Err(io::Error::last_os_error());
        }

        let mut backend = Self {
            child: Command::new(executable)
                .arg("--parent-stdin")
                .env("AGORA_PORT", "0")
                .creation_flags(CREATE_NO_WINDOW)
                .stdin(Stdio::piped())
                .stdout(Stdio::piped())
                .stderr(Stdio::null())
                .spawn()?,
            job,
        };
        if unsafe {
            AssignProcessToJobObject(backend.job.as_raw_handle(), backend.child.as_raw_handle())
        } == 0
        {
            return Err(io::Error::last_os_error());
        }
        let stdout = backend.child.stdout.take().expect("stdout was piped");
        let (ready_tx, ready_rx) = mpsc::sync_channel(1);
        thread::spawn(move || {
            let mut ready_tx = Some(ready_tx);
            for line in BufReader::new(stdout).lines().map_while(Result::ok) {
                if let Some(sender) = ready_tx.as_ref() {
                    if let Some(url) = ready_url(&line) {
                        let _ = sender.send(url);
                        ready_tx = None;
                    }
                }
            }
        });
        Ok((backend, ready_rx))
    }
}

fn ready_url(line: &str) -> Option<Url> {
    let start = line.find("http://127.0.0.1:")?;
    let url = Url::parse(line[start..].split_whitespace().next()?).ok()?;
    (url.host_str() == Some("127.0.0.1") && url.port()? != 0 && url.path() == "/").then_some(url)
}

fn show(app: &AppHandle) {
    if let Some(window) = app.get_webview_window(MAIN) {
        let _ = window.unminimize();
        let _ = window.show();
        let _ = window.set_focus();
    }
}

fn error(message: &str) {
    let caption: Vec<u16> = "Agora\0".encode_utf16().collect();
    let message: Vec<u16> = message.encode_utf16().chain([0]).collect();
    unsafe {
        MessageBoxW(
            ptr::null_mut(),
            message.as_ptr(),
            caption.as_ptr(),
            MB_ICONERROR,
        )
    };
}

fn startup_command() -> io::Result<String> {
    let executable = std::env::current_exe()?;
    Ok(format!("\"{}\" --background", executable.display()))
}

fn startup_enabled() -> bool {
    let Ok(expected) = startup_command() else {
        return false;
    };
    RegKey::predef(HKEY_CURRENT_USER)
        .open_subkey(RUN_KEY)
        .and_then(|key| key.get_value::<String, _>(RUN_VALUE))
        .is_ok_and(|value| value.eq_ignore_ascii_case(&expected))
}

fn set_startup(enabled: bool) -> io::Result<()> {
    let (key, _) = RegKey::predef(HKEY_CURRENT_USER).create_subkey(RUN_KEY)?;
    if enabled {
        key.set_value(RUN_VALUE, &startup_command()?)
    } else {
        key.delete_value(RUN_VALUE)
    }
}

fn setup(app: &mut tauri::App) -> Result<(), Box<dyn std::error::Error>> {
    let background = std::env::args().any(|argument| argument == "--background");
    let open = MenuItem::with_id(app, "open", "Agora’yı aç / Open Agora", true, None::<&str>)?;
    let startup = CheckMenuItem::with_id(
        app,
        "startup",
        "Windows ile başlat / Start with Windows",
        true,
        startup_enabled(),
        None::<&str>,
    )?;
    let quit = MenuItem::with_id(app, "quit", "Çıkış / Quit", true, None::<&str>)?;
    let menu = Menu::with_items(app, &[&open, &startup, &quit])?;
    let mut tray = TrayIconBuilder::new()
        .menu(&menu)
        .tooltip("Agora")
        .show_menu_on_left_click(false)
        .on_menu_event(move |app, event| match event.id().as_ref() {
            "open" => show(app),
            "startup" => {
                let result = startup
                    .is_checked()
                    .map_err(io::Error::other)
                    .and_then(set_startup);
                if let Err(cause) = result {
                    let _ = startup.set_checked(startup_enabled());
                    error(&format!("Başlangıç ayarı değiştirilemedi.\n\n{cause}"));
                }
            }
            "quit" => app.exit(0),
            _ => {}
        })
        .on_tray_icon_event(|tray, event| {
            if matches!(
                event,
                TrayIconEvent::Click {
                    button: MouseButton::Left,
                    button_state: MouseButtonState::Up,
                    ..
                }
            ) {
                show(tray.app_handle());
            }
        });
    if let Some(icon) = app.default_window_icon() {
        tray = tray.icon(icon.clone());
    }
    tray.build(app)?;

    let window_url = Arc::new(Mutex::new(None::<Url>));
    let allowed_url = Arc::clone(&window_url);
    let window = WebviewWindowBuilder::new(app, MAIN, WebviewUrl::App(PathBuf::from("index.html")))
        .title("Agora")
        .disable_drag_drop_handler()
        .inner_size(1170.0, 820.0)
        .min_inner_size(420.0, 520.0)
        .center()
        .visible(!background)
        .on_navigation(
            move |url| match &*allowed_url.lock().expect("navigation lock") {
                Some(server) => url.origin() == server.origin(),
                None => url.scheme() == "http" && url.host_str() == Some("tauri.localhost"),
            },
        )
        .on_new_window(|_, _| NewWindowResponse::Deny)
        .build()?;

    let (backend, ready) = Backend::start()?;
    app.manage(Mutex::new(Some(backend)));
    let handle = app.handle().clone();
    thread::spawn(move || {
        if let Ok(url) = ready.recv_timeout(Duration::from_secs(35)) {
            *window_url.lock().expect("navigation lock") = Some(url.clone());
            if window.navigate(url).is_ok() {
                return;
            }
        }
        let dispatch = handle.clone();
        let _ = handle.run_on_main_thread(move || {
            error("Agora’nın yerel hizmeti başlatılamadı. Uygulamayı yeniden açın.");
            dispatch.exit(1);
        });
    });
    Ok(())
}

fn main() {
    let result = tauri::Builder::default()
        .plugin(tauri_plugin_single_instance::init(|app, args, _cwd| {
            if !args.iter().any(|argument| argument == "--background") {
                show(app);
            }
        }))
        .setup(setup)
        .on_window_event(|window, event| {
            if let WindowEvent::CloseRequested { api, .. } = event {
                api.prevent_close();
                let _ = window.hide();
            }
        })
        .build(tauri::generate_context!());
    match result {
        Ok(app) => app.run(|handle, event| {
            if matches!(event, RunEvent::Exit) {
                if let Some(backend) = handle.try_state::<Mutex<Option<Backend>>>() {
                    backend.lock().expect("backend lock").take();
                }
            }
        }),
        Err(cause) => error(&format!("Agora açılamadı.\n\n{cause}")),
    }
}
