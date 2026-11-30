/* MotherTalk story engine (client side).
   Loads scenes from the JSON API, renders the visual-novel stage,
   records choices and submits quiz answers. No story text lives here;
   everything comes from the story JSON files. */
(function () {
  "use strict";
  var sceneId = START;
  var sceneCount = 0;

  function $(id) { return document.getElementById(id); }

  function post(url, data) {
    return fetch(url, {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify(data)
    }).then(function (r) { return r.json(); });
  }

  var finalScene = false;
  var completeShown = false;

  function showComplete() {
    if (completeShown) { return; }
    completeShown = true;
    var box = document.createElement("div");
    box.className = "complete";
    var h = document.createElement("h2");
    h.textContent = "Hongera! You finished the story.";
    box.appendChild(h);
    var p = document.createElement("p");
    p.textContent = "See your score, XP and finished stories on your dashboard.";
    box.appendChild(p);
    var a1 = document.createElement("a");
    a1.href = "/dashboard";
    a1.className = "btn";
    a1.textContent = "My dashboard";
    box.appendChild(a1);
    var a2 = document.createElement("a");
    a2.href = "/stories";
    a2.className = "btn secondary";
    a2.textContent = "All stories";
    box.appendChild(a2);
    $("stage").appendChild(box);
  }

  function render(scene) {
    sceneCount += 1;
    finalScene = !(scene.choices && scene.choices.length);
    $("character").textContent = scene.character || "";
    $("native").textContent = scene.native || scene.text || "";
    $("translation").textContent = scene.translation || "";
    $("art").src = scene.image ? "/static/" + scene.image : "";
    $("art").style.display = scene.image ? "" : "none";
    $("portrait").src = scene.character_img ? "/static/" + scene.character_img : "";
    $("portrait").style.display = scene.character_img ? "" : "none";

    var culture = $("culture");
    if (scene.culture) { culture.hidden = false; culture.textContent = "Culture note: " + scene.culture; }
    else { culture.hidden = true; }

    // Audio: a real native-speaker recording plays when one exists.
    // When a Swahili scene has no recording yet, the browser reads
    // the line aloud instead (speechSynthesis, Swahili voice if the
    // device has one), so the learner still hears the line. That is
    // a stand-in only: a native recording replaces it when one is
    // added. Kikuyu has no browser voice, so Kikuyu scenes without
    // a recording keep the short note and stay silent.
    var say = $("say"), clip = $("clip"), note = $("audio-note");
    if (scene.audio) {
      say.hidden = false;
      note.hidden = true;
      clip.src = "/audio/" + scene.audio;
      say.onclick = function () { clip.play(); };
    } else if (LANG === "Swahili" && "speechSynthesis" in window) {
      say.hidden = false;
      note.hidden = false;
      note.textContent = "No native recording yet — the browser reads this line for now.";
      say.onclick = function () {
        try { window.speechSynthesis.cancel(); } catch (e) {}
        var u = new SpeechSynthesisUtterance(scene.native || scene.text || "");
        u.lang = "sw-KE";
        u.rate = 0.9;
        var voices = window.speechSynthesis.getVoices() || [];
        for (var i = 0; i < voices.length; i++) {
          var l = (voices[i].lang || "").toLowerCase();
          if (l.indexOf("sw") === 0) { u.voice = voices[i]; break; }
        }
        window.speechSynthesis.speak(u);
      };
    } else {
      say.hidden = true;
      note.hidden = false;
      note.textContent = "Native-speaker audio for this scene is coming soon.";
    }

    // Voice recognition: the learner speaks the line aloud and the
    // browser listens, then checks what it heard against the line.
    // This is listening, not a robot voice: nothing here speaks.
    // It needs Chrome and a microphone. Chrome offers Swahili
    // recognition (sw-KE); Kikuyu has no code, so Swahili is used
    // as the closest one. A word counts if it matches, or if it
    // is close enough in sound that only a letter or two differs.
    setupSpeaking(scene.native || scene.text || "");

    $("reply").textContent = "";
    $("progress-line").textContent = "Scene " + sceneCount;

    var box = $("choices");
    box.innerHTML = "";
    (scene.choices || []).forEach(function (c, i) {
      var b = document.createElement("button");
      b.textContent = c.label;
      b.onclick = function () {
        post("/api/choice", { story_id: STORY, scene_id: sceneId, choice_index: i });
        if (c.reply) { $("reply").textContent = c.reply; }
        setTimeout(function () { load(c.next); }, c.reply ? 1800 : 0);
      };
      box.appendChild(b);
    });

    renderQuiz(scene);
    if (finalScene && (!scene.quizzes || !scene.quizzes.length)) { showComplete(); }
  }

  // Normalise a phrase for comparison: lower case, letters
  // and spaces only, so punctuation and capital letters do not
  // count against the learner.
  function wordsOf(text) {
    return (text || "").toLowerCase().replace(/[^a-z\u00e0-\u024f\s]/g, " ")
      .split(/\s+/).filter(function (w) { return w; });
  }

  // How many letter changes turn one word into another.
  // A small number means the two words sound alike, so the
  // listener can accept a near miss as a good try.
  function wordDistance(a, b) {
    var m = a.length, n = b.length;
    var prev = [], cur = [], i, j;
    for (j = 0; j <= n; j++) { prev[j] = j; }
    for (i = 1; i <= m; i++) {
      cur[0] = i;
      for (j = 1; j <= n; j++) {
        var cost = (a[i - 1] === b[j - 1]) ? 0 : 1;
        cur[j] = Math.min(prev[j] + 1, cur[j - 1] + 1, prev[j - 1] + cost);
      }
      var tmp = prev; prev = cur; cur = tmp;
    }
    return prev[n];
  }

  // A heard word counts if it is the same word, or so close
  // that only a letter or two is different. Short words get
  // less room, long words get a little more.
  function closeWord(target, heard) {
    if (target === heard) { return true; }
    var d = wordDistance(target, heard);
    var longest = Math.max(target.length, heard.length);
    if (longest <= 4) { return d <= 1; }
    return d <= 2;
  }

  var recog = null;
  function setupSpeaking(phrase) {
    var btn = $("speak"), out = $("speak-result");
    var SR = window.SpeechRecognition || window.webkitSpeechRecognition;
    if (!SR || !phrase) { btn.hidden = true; out.hidden = true; return; }
    btn.hidden = false;
    out.hidden = true;
    btn.onclick = function () {
      if (recog) { try { recog.stop(); } catch (e) {} }
      recog = new SR();
      recog.lang = (LANG === "Swahili") ? "sw-KE" : "sw-KE";
      recog.interimResults = false;
      recog.maxAlternatives = 1;
      out.hidden = false;
      out.textContent = "Listening... say the line out loud now.";
      btn.disabled = true;
      recog.onresult = function (ev) {
        var heard = ev.results[0][0].transcript || "";
        var target = wordsOf(phrase), got = wordsOf(heard);
        // Each word in the line counts if the learner said it
        // exactly, or said something close enough in sound that
        // only a letter or two is different. Words that were
        // not heard at all are listed, so the learner knows
        // what to practise.
        var hit = 0, missed = [];
        target.forEach(function (w) {
          var exact = got.indexOf(w) !== -1;
          var near = false;
          if (!exact) {
            for (var i = 0; i < got.length; i++) {
              if (closeWord(w, got[i])) { near = true; break; }
            }
          }
          if (exact || near) { hit += 1; }
          else { missed.push(w); }
        });
        var score = target.length ? hit / target.length : 0;
        var msg;
        if (score >= 0.8) {
          msg = "Hongera! You said it right. I heard: \"" + heard + "\"";
        } else if (score >= 0.5) {
          msg = "Very close! I heard: \"" + heard + "\". Try again, slowly.";
        } else {
          msg = "I heard: \"" + heard + "\". Try again, slowly.";
        }
        if (missed.length && score < 0.8) {
          msg += " Practise: " + missed.join(", ") + ".";
        }
        out.textContent = msg;
        btn.disabled = false;
      };
      recog.onerror = function (ev) {
        out.textContent = (ev.error === "not-allowed")
          ? "Microphone is blocked. Allow the microphone and try again."
          : "I could not hear that. Try again.";
        btn.disabled = false;
      };
      recog.onend = function () { btn.disabled = false; };
      try { recog.start(); } catch (e) {
        out.textContent = "Voice recognition did not start. Try Chrome.";
        btn.disabled = false;
      }
    };
  }

  function renderQuiz(scene) {
    var qz = $("quiz");
    qz.innerHTML = "";
    if (!scene.quizzes || !scene.quizzes.length) { qz.hidden = true; return; }
    qz.hidden = false;
    var answers = [];

    scene.quizzes.forEach(function (q, qi) {
      var d = document.createElement("div");
      d.className = "q";
      var p = document.createElement("p");
      p.textContent = q.question;
      d.appendChild(p);
      var opts = document.createElement("div");
      opts.className = "opts";
      q.options.forEach(function (opt, oi) {
        var b = document.createElement("button");
        b.type = "button";
        b.textContent = opt;
        b.onclick = function () {
          answers[qi] = oi;
          opts.querySelectorAll("button").forEach(function (x) { x.classList.remove("picked"); });
          b.classList.add("picked");
        };
        opts.appendChild(b);
      });
      d.appendChild(opts);
      qz.appendChild(d);
    });

    var sub = document.createElement("button");
    sub.textContent = "Check answers";
    sub.onclick = function () {
      post("/api/assessment/submit",
           { story_id: STORY, scene_id: sceneId, answers: answers })
        .then(function (res) {
          var msg = "You scored " + res.score + " out of " + res.total + ".";
          if (res.score === res.total) { msg += " Hongera! Perfect."; }
          $("reply").textContent = msg;
          qz.querySelectorAll("button").forEach(function (b) { b.disabled = true; });
          if (finalScene) { showComplete(); }
        });
    };
    qz.appendChild(sub);
  }

  function load(id) {
    sceneId = id;
    fetch("/api/story/" + STORY + "/scene/" + id)
      .then(function (r) { return r.json(); })
      .then(render);
  }

  load(START);
})();
