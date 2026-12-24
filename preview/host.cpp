// The real app without a dial. One line in, one picture out.
//
//   dt x y down clicks     time passes, a finger touches, the knob turns: answers with one picture
//   A1 ...                 a line from the computer, as over the cable: no answer
//   TXT slot text          a text from the computer
//   EVENTS                 answers with one line: turns, touch and mode since the last time
#include "../firmware/app.cpp"
#include <array>
#include <fstream>
#include <iostream>
#include <iterator>
#include <string>
#include <vector>

static std::array<uint16_t, 360 * 360> lcd;
void dial::buzz() {}
void dial::purr() {}
void dial::setBrightness(int) {}
void dial::push(const uint16_t *picture, int left, int top, int right, int bottom) {
  for (int y = top; y <= bottom; ++y)
    std::copy(picture + y * 360 + left, picture + y * 360 + right + 1, lcd.begin() + y * 360 + left);
}

int main(int argc, char **argv) {
  static std::vector<std::vector<char>> files;
  for (int i = 1; i < argc; ++i) {
    std::ifstream in(argv[i], std::ios::binary);
    files.emplace_back(std::istreambuf_iterator<char>(in), std::istreambuf_iterator<char>());
    const auto *data = reinterpret_cast<const uint8_t *>(files.back().data());
    const int before = app::castCount;
    auto add = [](const uint8_t *at) { app::casts[app::castCount++] = at; };
    if (files.back().size() > sizeof(Cast::Header) && !memcmp(data, "PALS", 4))
      Cast::each(data, files.back().size(), add); // The whole data area, as dial.py puts it on the board.
    else if (files.back().size() > sizeof(Cast::Header) && Cast::valid(data))
      add(data);
    if (app::castCount == before) {
      std::cerr << argv[i] << " is not a character\n";
      return 1;
    }
  }
  uint32_t now = 1;
  app::now = now;
  app::begin();
  if (!app::castCount)
    return 1;
  for (std::string line; std::getline(std::cin, line);) {
    unsigned dt;
    int x, y, down, clicks;
    char reply[48];
    if (line.rfind("A1 ", 0) == 0) {
      if (!app::command(line.c_str(), reply, sizeof(reply)) && !app::update(line.c_str()))
        std::cerr << "Not understood: " << line << "\n";
    } else if (line.rfind("TXT ", 0) == 0 && line.size() > 6) {
      const std::string head = line.substr(4, 1) + " " + std::to_string(line.size() - 6);
      if (app::texts.announce(head.c_str(), now)) {
        for (size_t i = 6; i < line.size(); ++i)
          app::texts.push(line[i]);
        app::texts.finish();
      }
    } else if (line == "EVENTS") {
      std::printf("%d %d %s\n", app::turns, app::touched, app::listening ? "listen" : app::status->code);
      app::turns = app::touched = 0;
    } else if (sscanf(line.c_str(), "%u %d %d %d %d", &dt, &x, &y, &down, &clicks) == 5) {
      now += dt;
      app::step({now, x, y, down != 0, clicks});
      std::fwrite(lcd.data(), 2, lcd.size(), stdout);
      std::fflush(stdout);
    }
  }
}
