/* What a C script can do. A script defines
 *
 *     void start(const Engine *engine);                  runs once when the game starts
 *     void step(const Engine *engine, double dt);        optional: 60 times a second in games
 *
 * Objects are numbers (Node); 0 means none. Keeping `engine` in a static variable is fine. */
#ifndef PYENGINE_ENGINE_H
#define PYENGINE_ENGINE_H

typedef int Node;
typedef struct Engine Engine;

struct Engine {
    Node script;                                 /* this script */
    Node (*parent)(Node node);
    Node (*find)(const char *path);              /* "Workspace/Door" or "Gui/Window/Score" */
    Node (*create)(const char *class_name, Node parent);
    void (*destroy)(Node node);

    double (*get)(Node node, const char *property);              /* numbers and true/false */
    void (*set)(Node node, const char *property, double value);
    void (*get3)(Node node, const char *property, double out[3]); /* position, size, color... */
    void (*set3)(Node node, const char *property, double x, double y, double z);
    void (*set_text)(Node node, const char *property, const char *text);
    int (*get_text)(Node node, const char *property, char *out, int room); /* its length */

    int (*key)(const char *name);                /* 1 while held: "W", "Space", "Left" */
    void (*connect)(Node node, const char *event, void (*handler)(Node other));
    void (*print)(const char *text);
};

#endif
